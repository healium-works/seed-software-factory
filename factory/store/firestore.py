"""Firestore-backed SessionStore (Native mode, transactional leases & totals)."""

from __future__ import annotations

from datetime import timedelta
from typing import Optional

from google.cloud import firestore

from factory.contracts.session import (
    ArtifactRef,
    JobExecutionRef,
    Lease,
    Session,
    SessionStatus,
    StepError,
    StepRecord,
    StepStatus,
    TokenUsage,
    utc_now,
)
from factory.contracts.workflow import WorkflowSpec


class FirestoreSessionStore:
    """Stores sessions in `sessions/{id}` and steps in `sessions/{id}/steps/{name}`."""

    SESSIONS_COLLECTION = "sessions"
    STEPS_SUBCOLLECTION = "steps"

    def __init__(
        self,
        project: Optional[str] = None,
        database: str = "(default)",
        client: Optional[firestore.Client] = None,
    ) -> None:
        self._db = client or firestore.Client(project=project, database=database)

    def _session_ref(self, session_id: str) -> firestore.DocumentReference:
        return self._db.collection(self.SESSIONS_COLLECTION).document(session_id)

    def _step_ref(
        self, session_id: str, step_name: str
    ) -> firestore.DocumentReference:
        return (
            self._session_ref(session_id)
            .collection(self.STEPS_SUBCOLLECTION)
            .document(step_name)
        )

    def create_session(self, session: Session, workflow: WorkflowSpec) -> Session:
        stored = session.model_copy(deep=True)
        stored.workflow_version = workflow.version
        batch = self._db.batch()
        s_ref = self._session_ref(stored.id)
        data = stored.model_dump(mode="json")
        data["step_order"] = workflow.step_names()
        batch.set(s_ref, data)
        for step in workflow.steps:
            rec = StepRecord(name=step.name, max_attempts=step.max_attempts)
            batch.set(
                self._step_ref(stored.id, step.name), rec.model_dump(mode="json")
            )
        batch.commit()
        return stored

    def get_session(self, session_id: str) -> Optional[Session]:
        snap = self._session_ref(session_id).get()
        if not snap.exists:
            return None
        return Session.model_validate(snap.to_dict())

    def list_sessions(self, limit: int = 50) -> list[Session]:
        query = (
            self._db.collection(self.SESSIONS_COLLECTION)
            .order_by("created_at", direction=firestore.Query.DESCENDING)
            .limit(limit)
        )
        return [Session.model_validate(doc.to_dict()) for doc in query.stream()]

    def update_session(
        self,
        session_id: str,
        *,
        status: Optional[SessionStatus] = None,
        current_step: Optional[str] = None,
        commit: Optional[str] = None,
        error: Optional[StepError] = None,
    ) -> Session:
        ref = self._session_ref(session_id)
        updates: dict[str, object] = {"updated_at": utc_now().isoformat()}
        if status is not None:
            updates["status"] = status.value
        if current_step is not None:
            updates["current_step"] = current_step
        if commit is not None:
            updates["spec.commit"] = commit
        if error is not None:
            updates["error"] = error.model_dump(mode="json")
        ref.update(updates)
        result = self.get_session(session_id)
        if result is None:
            raise KeyError(f"Session '{session_id}' not found")
        return result

    def get_step(self, session_id: str, step_name: str) -> Optional[StepRecord]:
        snap = self._step_ref(session_id, step_name).get()
        if not snap.exists:
            return None
        return StepRecord.model_validate(snap.to_dict())

    def list_steps(self, session_id: str) -> list[StepRecord]:
        s_snap = self._session_ref(session_id).get()
        if not s_snap.exists:
            return []
        s_data = s_snap.to_dict() or {}
        step_order: list[str] = s_data.get("step_order", [])
        docs = {
            doc.id: StepRecord.model_validate(doc.to_dict())
            for doc in self._session_ref(session_id)
            .collection(self.STEPS_SUBCOLLECTION)
            .stream()
        }
        if step_order:
            return [docs[name] for name in step_order if name in docs]
        return list(docs.values())

    def start_step_attempt(
        self,
        session_id: str,
        step_name: str,
        job: Optional[JobExecutionRef] = None,
    ) -> StepRecord:
        s_ref = self._session_ref(session_id)
        st_ref = self._step_ref(session_id, step_name)
        transaction = self._db.transaction()

        @firestore.transactional
        def _txn(txn: firestore.Transaction) -> StepRecord:
            snap = st_ref.get(transaction=txn)
            if not snap.exists:
                raise KeyError(
                    f"Step '{step_name}' not found in session '{session_id}'"
                )
            step = StepRecord.model_validate(snap.to_dict())
            now = utc_now()
            step.status = StepStatus.RUNNING
            step.attempt += 1
            step.started_at = now
            step.ended_at = None
            step.error = None
            if job is not None:
                step.job = job
            txn.set(st_ref, step.model_dump(mode="json"))
            txn.update(
                s_ref,
                {
                    "status": SessionStatus.RUNNING.value,
                    "current_step": step_name,
                    "updated_at": now.isoformat(),
                },
            )
            return step

        return _txn(transaction)

    def complete_step(
        self,
        session_id: str,
        step_name: str,
        *,
        status: StepStatus,
        manifest: Optional[list[ArtifactRef]] = None,
        usage: Optional[TokenUsage] = None,
        error: Optional[StepError] = None,
    ) -> StepRecord:
        s_ref = self._session_ref(session_id)
        st_ref = self._step_ref(session_id, step_name)
        transaction = self._db.transaction()

        @firestore.transactional
        def _txn(txn: firestore.Transaction) -> StepRecord:
            s_snap = s_ref.get(transaction=txn)
            st_snap = st_ref.get(transaction=txn)
            if not s_snap.exists or not st_snap.exists:
                raise KeyError(
                    f"Step '{step_name}' or session '{session_id}' not found"
                )
            session = Session.model_validate(s_snap.to_dict())
            step = StepRecord.model_validate(st_snap.to_dict())
            now = utc_now()
            step.status = status
            step.ended_at = now
            if manifest is not None:
                step.manifest = list(manifest)
            if usage is not None:
                step.usage = usage
                session.totals.input_tokens += usage.input_tokens
                session.totals.output_tokens += usage.output_tokens
                session.totals.cost_usd = round(
                    session.totals.cost_usd + usage.cost_usd, 6
                )
            if error is not None:
                step.error = error
            txn.set(st_ref, step.model_dump(mode="json"))
            txn.update(
                s_ref,
                {
                    "totals": session.totals.model_dump(mode="json"),
                    "updated_at": now.isoformat(),
                },
            )
            return step

        return _txn(transaction)

    def acquire_lease(self, session_id: str, owner: str, ttl_seconds: int) -> bool:
        s_ref = self._session_ref(session_id)
        transaction = self._db.transaction()

        @firestore.transactional
        def _txn(txn: firestore.Transaction) -> bool:
            snap = s_ref.get(transaction=txn)
            if not snap.exists:
                return False
            session = Session.model_validate(snap.to_dict())
            now = utc_now()
            if (
                session.lease is not None
                and session.lease.owner != owner
                and session.lease.expires_at > now
            ):
                return False
            new_lease = Lease(
                owner=owner, expires_at=now + timedelta(seconds=ttl_seconds)
            )
            txn.update(
                s_ref,
                {
                    "lease": new_lease.model_dump(mode="json"),
                    "updated_at": now.isoformat(),
                },
            )
            return True

        return _txn(transaction)

    def release_lease(self, session_id: str, owner: str) -> None:
        s_ref = self._session_ref(session_id)
        transaction = self._db.transaction()

        @firestore.transactional
        def _txn(txn: firestore.Transaction) -> None:
            snap = s_ref.get(transaction=txn)
            if not snap.exists:
                return
            session = Session.model_validate(snap.to_dict())
            if session.lease and session.lease.owner == owner:
                txn.update(
                    s_ref,
                    {
                        "lease": None,
                        "updated_at": utc_now().isoformat(),
                    },
                )

        _txn(transaction)
