"""请求 / 响应模型。Out 模型必须覆盖全部持久化字段与派生字段。"""

from typing import Optional

from pydantic import BaseModel, Field


# ---------------- 宠物 ----------------
class PetCreate(BaseModel):
    name: str
    species: str = "猫"
    breed: str = ""
    gender: str = ""
    birthday: str = ""
    weight: Optional[float] = None
    photo: str = ""
    note: str = ""
    archived: int = 0


class PetUpdate(BaseModel):
    name: Optional[str] = None
    species: Optional[str] = None
    breed: Optional[str] = None
    gender: Optional[str] = None
    birthday: Optional[str] = None
    weight: Optional[float] = None
    photo: Optional[str] = None
    note: Optional[str] = None
    archived: Optional[int] = None


class PetOut(BaseModel):
    id: int
    name: str
    species: str
    breed: str
    gender: str
    birthday: str
    weight: Optional[float] = None
    photo: str
    note: str
    archived: int
    created_at: str
    age_text: str = ""
    stats: dict = Field(default_factory=dict)
    next_deworm: str = ""
    next_vaccine: str = ""
    last_log_date: str = ""


# ---------------- 食品 ----------------
class FoodCreate(BaseModel):
    pet_id: Optional[int] = None
    category: str = "主粮"
    brand: str = ""
    name: str
    spec: str = ""
    barcode: str = ""
    price: Optional[float] = None
    purchase_date: str = ""
    channel: str = ""
    production_date: str = ""
    shelf_life_days: Optional[int] = None
    expiry_date: str = ""
    opened_date: str = ""
    days_after_open: Optional[int] = None
    quantity: Optional[float] = None
    unit: str = "g"
    daily_consumption: Optional[float] = None
    image: str = ""
    note: str = ""


class FoodUpdate(BaseModel):
    pet_id: Optional[int] = None
    category: Optional[str] = None
    brand: Optional[str] = None
    name: Optional[str] = None
    spec: Optional[str] = None
    barcode: Optional[str] = None
    price: Optional[float] = None
    purchase_date: Optional[str] = None
    channel: Optional[str] = None
    production_date: Optional[str] = None
    shelf_life_days: Optional[int] = None
    expiry_date: Optional[str] = None
    opened_date: Optional[str] = None
    days_after_open: Optional[int] = None
    quantity: Optional[float] = None
    unit: Optional[str] = None
    daily_consumption: Optional[float] = None
    image: Optional[str] = None
    note: Optional[str] = None


class FoodOut(BaseModel):
    id: int
    pet_id: Optional[int] = None
    category: str
    brand: str
    name: str
    spec: str
    barcode: str
    price: Optional[float] = None
    purchase_date: str
    channel: str
    production_date: str
    shelf_life_days: Optional[int] = None
    expiry_date: str
    opened_date: str
    days_after_open: Optional[int] = None
    quantity: Optional[float] = None
    unit: str
    daily_consumption: Optional[float] = None
    image: str
    note: str
    created_at: str
    effective_expiry: str = ""
    days_left: Optional[int] = None
    expiry_status: str = "none"
    stock_status: str = "unknown"
    est_days_left: Optional[int] = None
    run_out_date: str = ""
    is_opened: bool = False
    pet_name: str = ""


class FoodOpen(BaseModel):
    opened_date: str = ""
    days_after_open: Optional[int] = None


class FoodConsume(BaseModel):
    amount: float


# ---------------- 健康记录 ----------------
class HealthCreate(BaseModel):
    pet_id: Optional[int] = None
    type: str = "deworm_internal"
    brand: str = ""
    product_name: str = ""
    dosage: str = ""
    date: str = ""
    cycle_days: Optional[int] = None
    next_date: str = ""
    remind_days: Optional[int] = None
    cost: Optional[float] = None
    note: str = ""
    attachment: str = ""


class HealthUpdate(BaseModel):
    pet_id: Optional[int] = None
    type: Optional[str] = None
    brand: Optional[str] = None
    product_name: Optional[str] = None
    dosage: Optional[str] = None
    date: Optional[str] = None
    cycle_days: Optional[int] = None
    next_date: Optional[str] = None
    remind_days: Optional[int] = None
    cost: Optional[float] = None
    note: Optional[str] = None
    attachment: Optional[str] = None


class HealthOut(BaseModel):
    id: int
    pet_id: Optional[int] = None
    type: str
    brand: str
    product_name: str
    dosage: str
    date: str
    cycle_days: Optional[int] = None
    next_date: str
    remind_days: Optional[int] = None
    cost: Optional[float] = None
    note: str
    attachment: str
    created_at: str
    computed_next_date: str = ""
    days_until_next: Optional[int] = None
    due_status: str = "none"
    pet_name: str = ""


# ---------------- 用品 ----------------
class SupplyCreate(BaseModel):
    pet_id: Optional[int] = None
    category: str = "药品"
    brand: str = ""
    name: str
    spec: str = ""
    price: Optional[float] = None
    purchase_date: str = ""
    production_date: str = ""
    expiry_date: str = ""
    quantity: Optional[float] = None
    unit: str = "件"
    low_stock: Optional[float] = None
    image: str = ""
    note: str = ""


class SupplyUpdate(BaseModel):
    pet_id: Optional[int] = None
    category: Optional[str] = None
    brand: Optional[str] = None
    name: Optional[str] = None
    spec: Optional[str] = None
    price: Optional[float] = None
    purchase_date: Optional[str] = None
    production_date: Optional[str] = None
    expiry_date: Optional[str] = None
    quantity: Optional[float] = None
    unit: Optional[str] = None
    low_stock: Optional[float] = None
    image: Optional[str] = None
    note: Optional[str] = None


class SupplyOut(BaseModel):
    id: int
    pet_id: Optional[int] = None
    category: str
    brand: str
    name: str
    spec: str
    price: Optional[float] = None
    purchase_date: str
    production_date: str
    expiry_date: str
    quantity: Optional[float] = None
    unit: str
    low_stock: Optional[float] = None
    image: str
    note: str
    created_at: str
    days_left: Optional[int] = None
    expiry_status: str = "none"
    stock_status: str = "unknown"
    pet_name: str = ""


class SupplyAdjust(BaseModel):
    delta: float


# ---------------- 日常记录 ----------------
class DailyCreate(BaseModel):
    pet_id: Optional[int] = None
    type: str = "other"
    date: str = ""
    title: str = ""
    detail: str = ""
    value: Optional[float] = None
    product: str = ""
    status: str = "正常"
    note: str = ""
    photo: str = ""


class DailyUpdate(BaseModel):
    pet_id: Optional[int] = None
    type: Optional[str] = None
    date: Optional[str] = None
    title: Optional[str] = None
    detail: Optional[str] = None
    value: Optional[float] = None
    product: Optional[str] = None
    status: Optional[str] = None
    note: Optional[str] = None
    photo: Optional[str] = None


class DailyOut(BaseModel):
    id: int
    pet_id: Optional[int] = None
    type: str
    date: str
    title: str
    detail: str
    value: Optional[float] = None
    product: str
    status: str
    note: str
    photo: str
    created_at: str
    pet_name: str = ""


# ---------------- 提醒 ----------------
class ReminderCreate(BaseModel):
    pet_id: Optional[int] = None
    title: str
    type: str = "custom"
    remind_at: str = ""
    repeat_days: Optional[int] = None
    channel: str = "default"
    enabled: int = 1
    note: str = ""


class ReminderUpdate(BaseModel):
    pet_id: Optional[int] = None
    title: Optional[str] = None
    type: Optional[str] = None
    remind_at: Optional[str] = None
    repeat_days: Optional[int] = None
    channel: Optional[str] = None
    enabled: Optional[int] = None
    note: Optional[str] = None


class ReminderOut(BaseModel):
    id: int
    pet_id: Optional[int] = None
    title: str
    type: str
    remind_at: str
    repeat_days: Optional[int] = None
    channel: str
    enabled: int
    note: str
    last_sent: str
    created_at: str
    days_until: Optional[int] = None
    pet_name: str = ""


# ---------------- 响应事件 / 提醒条 ----------------
class EventOut(BaseModel):
    date: str
    kind: str
    title: str
    subtitle: str = ""
    pet_id: Optional[int] = None
    pet_name: str = ""
    ref_type: str = ""
    ref_id: Optional[int] = None
    level: str = "info"


class AlertOut(BaseModel):
    level: str
    category: str
    title: str
    detail: str = ""
    date: str = ""
    pet_id: Optional[int] = None
    pet_name: str = ""
    ref_type: str = ""
    ref_id: Optional[int] = None
    dedupe_key: str = ""


class UploadOut(BaseModel):
    url: str
    name: str
    size: int
