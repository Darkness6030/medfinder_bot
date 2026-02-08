from collections import Counter
from datetime import datetime
from typing import List

from async_lru import alru_cache
from gspread_asyncio import AsyncioGspreadClientManager
from oauth2client.service_account import ServiceAccountCredentials
from rewire import simple_plugin

from src.models import DoctorData

CREDS_SCOPE = ['https://spreadsheets.google.com/feeds', 'https://www.googleapis.com/auth/drive']
CREDS_FILENAME = 'assets/google_credentials.json'
SHEET_NAME = 'Добавление специалистов в бота (Ответы)'


def load_creds():
    return ServiceAccountCredentials.from_json_keyfile_name(CREDS_FILENAME, CREDS_SCOPE)


plugin = simple_plugin()
client_manager = AsyncioGspreadClientManager(load_creds)


@alru_cache(ttl=600)
async def load_doctors() -> List[DoctorData]:
    client = await client_manager.authorize()
    spreadsheet = await client.open(SHEET_NAME)

    worksheet = await spreadsheet.get_sheet1()
    records = await worksheet.get_all_records(numericise_ignore=['all'])

    doctors = []
    for record in records:
        if record['Одобрен:'] == 'FALSE':
            continue

        doctors.append(DoctorData(
            timestamp=datetime.strptime(record['Отметка времени'], '%d.%m.%Y %H:%M:%S'),
            full_name=record['Ваше ФИО:'],
            city_name=record['Ваш город:'],
            specialization=record['Ваша специализация:'],
            expert_areas=record['Области, в которых вы - эксперт:'],
            experience=record['Ваш стаж работы:'],
            reviews_link=record['Ссылка на ваши отзывы (необязательно):'],
            publications_link=record['Ссылка на ваши научные публикации (необязательно):'],
            clinic=record['Клиника, где вы работаете:'],
            contacts=record['Ваши контакты для связи:']
        ))

    return doctors


@alru_cache(ttl=600)
async def load_city_names() -> List[str]:
    client = await client_manager.authorize()
    spreadsheet = await client.open(SHEET_NAME)

    worksheet = await spreadsheet.get_sheet1()
    column = await worksheet.col_values(3)

    city_names = [city_name.strip() for city_name in column[1:] if city_name.strip()]
    return sorted(set(city_names))


@alru_cache(ttl=600)
async def load_specializations() -> List[str]:
    client = await client_manager.authorize()
    spreadsheet = await client.open(SHEET_NAME)

    worksheet = await spreadsheet.get_sheet1()
    column_values = await worksheet.col_values(4)

    cleaned_values = map(str, column_values[1:])
    result_values = []

    for value in cleaned_values:
        value = value.strip()
        if not value:
            continue

        parts = [part.strip() for part in value.split(',') if part.strip()]
        for part in parts:
            if len(part) <= 20:
                result_values.append(part)

    value_counter = Counter(result_values)
    return sorted(
        value_counter.keys(),
        key=lambda specialization: (-value_counter[specialization], specialization)
    )
