from uuid import UUID

from app.schemas.inputs import Input


class RecoverExecution(Input):
    execution_id: UUID
