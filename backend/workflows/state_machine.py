"""Validated Loan Workflow State Machine (public status + internal state)."""

from backend.core.schemas import InternalWorkflowState, LoanStatus

ALLOWED_PUBLIC_TRANSITIONS: dict[LoanStatus, set[LoanStatus]] = {
    LoanStatus.SUBMITTED: {LoanStatus.UNDER_REVIEW, LoanStatus.DISPUTED, LoanStatus.REJECTED},
    LoanStatus.UNDER_REVIEW: {
        LoanStatus.APPROVED,
        LoanStatus.REJECTED,
        LoanStatus.DISPUTED,
    },
    LoanStatus.APPROVED: {LoanStatus.ACTIVE, LoanStatus.DISPUTED, LoanStatus.REJECTED},
    LoanStatus.DISPUTED: {LoanStatus.UNDER_REVIEW, LoanStatus.APPROVED, LoanStatus.REJECTED},
    LoanStatus.ACTIVE: {LoanStatus.CLOSED, LoanStatus.DISPUTED},
    LoanStatus.REJECTED: set(),
    LoanStatus.CLOSED: set(),
}


class InvalidStateTransitionError(ValueError):
    """Raised when a loan state transition violates workflow rules."""


def assert_public_transition(current: LoanStatus, target: LoanStatus) -> None:
    if current == target:
        return
    allowed = ALLOWED_PUBLIC_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise InvalidStateTransitionError(
            f"Invalid loan status transition from {current.value} to {target.value}"
        )


def map_internal_to_public(internal: InternalWorkflowState) -> LoanStatus:
    mapping = {
        InternalWorkflowState.RISK_ASSESSMENT_PENDING: LoanStatus.SUBMITTED,
        InternalWorkflowState.WAITING_FOR_MODEL: LoanStatus.UNDER_REVIEW,
        InternalWorkflowState.DOCUMENT_REVIEW_PENDING: LoanStatus.UNDER_REVIEW,
        InternalWorkflowState.MAKER_PROPOSED: LoanStatus.UNDER_REVIEW,
        InternalWorkflowState.CHECKER_PENDING: LoanStatus.UNDER_REVIEW,
        InternalWorkflowState.OFFER_PENDING: LoanStatus.APPROVED,
        InternalWorkflowState.AGREEMENT_ACCEPTED: LoanStatus.APPROVED,
        InternalWorkflowState.ESCROW_PENDING: LoanStatus.APPROVED,
        InternalWorkflowState.ESCROW_FUNDED: LoanStatus.APPROVED,
        InternalWorkflowState.TECHNICAL_HOLD: LoanStatus.UNDER_REVIEW,
        InternalWorkflowState.NEGOTIATING: LoanStatus.DISPUTED,
        InternalWorkflowState.DISBURSEMENT_PENDING: LoanStatus.APPROVED,
        InternalWorkflowState.REPAYING: LoanStatus.ACTIVE,
        InternalWorkflowState.WITHDRAWAL_REVIEW: LoanStatus.DISPUTED,
        InternalWorkflowState.COMPLETED: LoanStatus.CLOSED,
        InternalWorkflowState.REJECTED: LoanStatus.REJECTED,
    }
    return mapping[internal]
