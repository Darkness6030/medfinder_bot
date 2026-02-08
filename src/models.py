from datetime import datetime
from typing import Optional

from pydantic import BaseModel
from rewire_sqlmodel import SQLModel, transaction
from sqlalchemy import BigInteger
from sqlmodel import Field


class User(SQLModel, table=True):
    id: int = Field(primary_key=True, sa_type=BigInteger)
    created_at: datetime = Field(default_factory=datetime.now)

    name: str
    username: Optional[str]
    input_fio: Optional[str] = None
    input_age: Optional[int] = None

    @classmethod
    async def get_by_id(cls, user_id: int) -> Optional['User']:
        return await cls.select().where(cls.id == user_id).first()

    @classmethod
    @transaction(0)
    async def get_or_create(cls, user_id: int, **kwargs) -> 'User':
        return await cls.get_by_id(user_id) or cls(id=user_id, **kwargs).add()


class DoctorData(BaseModel):
    timestamp: datetime
    full_name: str
    city_name: str
    specialization: str
    expert_areas: str
    experience: str
    reviews_link: str
    publications_link: str
    clinic: str
    contacts: str

    def display_text(self) -> str:
        result_lines = [
            f'👤 <b>{self.full_name}</b>, {self.specialization.lower()}',
            f'📍 {self.city_name}',
            f'<b>Стаж:</b> {self.experience}',
        ]

        if self.clinic:
            result_lines.append(f'<b>Клиника:</b> {self.clinic}\n')

        if self.expert_areas:
            result_lines.append(f'<b>Области работы:</b>\n{self.expert_areas}\n')

        if self.reviews_link:
            result_lines.append(f'<b>Отзывы:</b>\n{self.reviews_link}\n')

        if self.publications_link:
            result_lines.append(f'<b>Публикации:</b>\n{self.publications_link}\n')

        result_lines.append(f'<b>Контакты для записи:</b>\n{self.contacts}')
        return '\n'.join(result_lines)
