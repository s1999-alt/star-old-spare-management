from datetime import datetime

from ninja import Schema
from pydantic import Field

from vehicles.schemas import AuthorRef


class AttachmentOut(Schema):
    id: int
    name: str
    kind: str
    category: str
    url: str = Field(validation_alias='view_url')
    uploaded_by: AuthorRef | None
    created_at: datetime
