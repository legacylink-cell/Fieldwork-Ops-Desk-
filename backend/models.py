import os
from typing import List, Optional, Literal, Type

from pydantic import BaseModel, Field, create_model

from core import BaseDocument

ProjectStatus = Literal["Scoping", "Building", "Live", "Paused"]
AutomationStatus = Literal["Live", "Building", "Paused"]
InvoiceStatus = Literal["Paid", "Due"]
RequestStatus = Literal["Requested", "Scoping", "Quoted", "In progress", "Live", "Declined"]
MONTH_RE = r"^\d{4}-(0[1-9]|1[0-2])$"
DATE_RE = r"^\d{4}-\d{2}-\d{2}$"


class User(BaseDocument):
    email: str
    name: str = ""
    company: str = ""
    role: Literal["client", "admin"] = "client"
    picture: Optional[str] = None
    providers: List[str] = Field(default_factory=list)
    tools: dict = Field(default_factory=dict)
    free_access: dict = Field(default_factory=dict)
    email_verified: Optional[bool] = None
    trial: Optional[dict] = None
    suspended: bool = False
    disabled_at: Optional[str] = None
    tools_model: str = "Claude Sonnet 5.5"
    chat_limit_override: Optional[int] = None
    email_limit_override: Optional[int] = None
    test_timing: bool = False
    created_env: str = Field(default_factory=lambda: os.environ.get("APP_ENV", "preview").strip().lower())
    created_at: str


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    status: ProjectStatus = "Scoping"
    description: str = Field(default="", max_length=2000)
    due_date: Optional[str] = Field(default=None, pattern=DATE_RE)


class AutomationIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    status: AutomationStatus = "Live"
    hours_per_week: float = Field(default=0, ge=0, le=1000)
    description: str = Field(default="", max_length=2000)
    started_on: Optional[str] = Field(default=None, pattern=DATE_RE)


class SavingsIn(BaseModel):
    month: str = Field(pattern=MONTH_RE, description="YYYY-MM")
    hours: float = Field(ge=0, le=100000)
    dollars: float = Field(ge=0, le=100000000)
    note: str = Field(default="", max_length=500)


class InvoiceIn(BaseModel):
    number: str = Field(min_length=1, max_length=40)
    date: str = Field(pattern=DATE_RE)
    amount: float = Field(ge=0, le=100000000)
    status: InvoiceStatus = "Due"
    description: str = Field(default="", max_length=500)


class ClientOwned(BaseDocument):
    client_id: str
    created_at: str
    updated_at: Optional[str] = None


class Project(ClientOwned, ProjectIn):
    pass


class Automation(ClientOwned, AutomationIn):
    pass


class SavingsEntry(ClientOwned, SavingsIn):
    pass


class Invoice(ClientOwned, InvoiceIn):
    pass


class Message(BaseDocument):
    client_id: str
    sender: Literal["client", "admin"]
    sender_name: str = ""
    body: str
    read_by_admin: bool = False
    read_by_client: bool = False
    created_at: str


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class CatalogIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: Optional[str] = Field(default=None, max_length=120, pattern=r"^[a-z0-9-]+$")
    description: str = Field(default="", max_length=2000)
    setup_price: float = Field(ge=0, le=1000000)
    monthly_price: float = Field(ge=0, le=100000)
    hours_per_week: float = Field(ge=0, le=1000)
    category: str = Field(default="", max_length=60)
    hidden: bool = False
    sort: int = 0


class CatalogItem(BaseDocument, CatalogIn):
    slug: str
    created_at: str
    updated_at: Optional[str] = None


class AutomationRequest(BaseDocument):
    client_id: str
    client_name: str = ""
    client_company: str = ""
    catalog_id: str
    catalog_slug: str
    catalog_name: str
    note: str = ""
    status: RequestStatus = "Requested"
    created_at: str
    updated_at: str


class RequestIn(BaseModel):
    catalog_id: str
    note: str = Field(default="", max_length=2000)


class RequestStatusIn(BaseModel):
    status: RequestStatus


class MonthPoint(BaseModel):
    month: str
    hours: float
    dollars: float


class Totals(BaseModel):
    hours: float
    dollars: float
    entries: int


class AuditSummary(BaseModel):
    id: str
    created_at: str
    company_name: str
    headline: str
    model_label: str
    hours_week: float
    annual_usd: int


def partial(model: Type[BaseModel]) -> Type[BaseModel]:
    # Loose patch shape; merged result is re-validated against the full model.
    fields = {name: (Optional[f.annotation], None) for name, f in model.model_fields.items()}
    return create_model(f"{model.__name__}Patch", **fields)
