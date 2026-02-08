import asyncio
from typing import Optional

from aiogram import Router, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from rewire import simple_plugin
from rewire_sqlmodel import transaction

from src import sheets, utils
from src.models import User, DoctorData

plugin = simple_plugin()
router = Router()


class UserState(StatesGroup):
    enter_fio = State()
    enter_age = State()
    choose_city_name = State()
    choose_specialization = State()
    enter_specialization = State()
    enter_problems = State()
    browse_doctors = State()


class StartFlowCallback(CallbackData, prefix='start_flow'):
    pass


class ChooseCityCallback(CallbackData, prefix='choose_city'):
    city_name: Optional[str] = None


class ChooseSpecializationCallback(CallbackData, prefix='choose_spec'):
    specialization: Optional[str] = None


class EnterSpecializationCallback(CallbackData, prefix='enter_spec'):
    pass


class BrowseDoctorsCallback(CallbackData, prefix='browse_doctors'):
    direction: int = 0


def create_city_names_keyboard(city_names: list[str]) -> InlineKeyboardMarkup:
    inline_keyboard = InlineKeyboardBuilder()
    for city_name in city_names:
        inline_keyboard.button(text=city_name, callback_data=ChooseCityCallback(city_name=city_name))

    inline_keyboard.button(text='Не важно', callback_data=ChooseCityCallback())
    return inline_keyboard.adjust(1).as_markup()


def create_specializations_keyboard(specializations: list[str]) -> InlineKeyboardMarkup:
    inline_keyboard = InlineKeyboardBuilder()
    inline_keyboard.button(text='Терапевт', callback_data=ChooseSpecializationCallback(specialization='Терапевт'))

    for specialization in specializations[:2]:
        inline_keyboard.button(text=specialization, callback_data=ChooseSpecializationCallback(specialization=specialization))

    inline_keyboard.button(text='Я не знаю', callback_data=ChooseSpecializationCallback())
    inline_keyboard.button(text='Ввести вручную', callback_data=EnterSpecializationCallback())
    return inline_keyboard.adjust(1).as_markup()


def create_browse_doctors_keyboard(doctors: list[DoctorData]) -> InlineKeyboardMarkup:
    inline_keyboard = InlineKeyboardBuilder()
    if len(doctors) > 1:
        inline_keyboard.button(text='⬅️ Назад', callback_data=BrowseDoctorsCallback(direction=-1))
        inline_keyboard.button(text='Вперёд ➡️', callback_data=BrowseDoctorsCallback(direction=1))

    inline_keyboard.button(text='Вернуться в начало', callback_data=StartFlowCallback())
    return inline_keyboard.adjust(2).as_markup()


@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await User.get_or_create(
        message.from_user.id,
        name=message.from_user.full_name,
        username=message.from_user.username
    )

    await state.clear()
    await message.answer(
        '👋 Добро пожаловать! Давайте вместе подберём для вас подходящего врача. Нажмите кнопку ниже, чтобы начать подробный и удобный подбор.',
        reply_markup=InlineKeyboardBuilder()
        .button(text='Начать подбор врача', callback_data=StartFlowCallback())
        .adjust(1).as_markup()
    )


@router.callback_query(StartFlowCallback.filter())
@transaction(1)
async def start_flow_callback(callback: CallbackQuery, state: FSMContext):
    user = await User.get_by_id(callback.from_user.id)
    if not user.input_fio:
        await state.set_state(UserState.enter_fio)
        await callback.message.answer('Пожалуйста, укажите ваше ФИО, чтобы мы могли вас запомнить:')
    elif not user.input_age:
        await state.set_state(UserState.enter_age)
        await callback.message.answer('Пожалуйста, укажите, ваш возраст. Это важно, чтобы подобрать специалиста, который лучше всего подходит именно вам:')
    else:
        status_message = await callback.message.answer('⏳ Загрузка...')
        await state.set_state(UserState.choose_city_name)
        await callback.message.delete()

        city_names = await sheets.load_city_names()
        await status_message.edit_text(
            'Для начала, выберите город, в котором вам будет удобно посетить врача:',
            reply_markup=create_city_names_keyboard(city_names)
        )


@router.message(UserState.enter_fio, F.text)
@transaction(1)
async def enter_fio_handler(message: Message, state: FSMContext):
    user = await User.get_by_id(message.from_user.id)
    user.input_fio = message.text
    user.add()

    await state.set_state(UserState.enter_age)
    await message.answer('Пожалуйста, укажите, ваш возраст. Это важно, чтобы подобрать специалиста, который лучше всего подходит именно вам:')


@router.message(UserState.enter_age, F.text)
@transaction(1)
async def enter_age_handler(message: Message, state: FSMContext):
    try:
        input_age = int(message.text)
    except ValueError:
        return await message.answer('Возраст должен быть числом. Пожалуйста, введите корректное значение — например, 25.')

    if not 1 <= input_age <= 100:
        return await message.answer('Пожалуйста, введите реальный возраст от 1 до 100 лет.')

    user = await User.get_by_id(message.from_user.id)
    user.input_age = input_age
    user.add()

    status_message = await message.answer('⏳ Загрузка...')
    await state.set_state(UserState.choose_city_name)

    city_names = await sheets.load_city_names()
    await status_message.edit_text(
        'Отлично! Теперь выберите город, в котором вам будет удобно посетить врача:',
        reply_markup=create_city_names_keyboard(city_names)
    )


@router.callback_query(UserState.choose_city_name, ChooseCityCallback.filter())
async def choose_city_name_callback(callback: CallbackQuery, callback_data: ChooseCityCallback, state: FSMContext):
    await callback.message.edit_text('⏳ Загрузка...')
    await state.update_data(city_name=callback_data.city_name)
    await state.set_state(UserState.choose_specialization)

    specializations = await sheets.load_specializations()
    await callback.message.edit_text(
        'Хорошо! Теперь выберите нужную специальность врача. Если сомневаетесь — можете нажать «Я не знаю»:',
        reply_markup=create_specializations_keyboard(specializations)
    )


@router.callback_query(UserState.choose_specialization, EnterSpecializationCallback.filter())
async def enter_specialization_callback(callback: CallbackQuery, state: FSMContext):
    await state.set_state(UserState.enter_specialization)
    await callback.message.edit_text('Напишите, какой конкретно врач вам нужен:')


@router.callback_query(UserState.choose_specialization, ChooseSpecializationCallback.filter())
async def choose_specialization_callback(callback: CallbackQuery, callback_data: ChooseSpecializationCallback, state: FSMContext):
    await state.update_data(specialization=callback_data.specialization)
    await state.set_state(UserState.enter_problems)
    await callback.message.edit_text('Напишите, пожалуйста, ваш диагноз (болезнь).\nЕсли не знаете, опишите ключевые симптомы или то, что вызывает беспокойство.\n\nЧем подробнее — тем точнее подбор врача:')


@router.message(UserState.enter_specialization, F.text)
async def enter_specialization_handler(message: Message, state: FSMContext):
    await state.update_data(specialization=message.text)
    await state.set_state(UserState.enter_problems)
    await message.answer('Опишите, пожалуйста, ваши симптомы или то, что вызывает беспокойство. Чем подробнее — тем точнее подбор врача:')


@router.message(UserState.enter_problems, F.text)
async def enter_problems_handler(message: Message, state: FSMContext):
    city_name = await state.get_value('city_name')
    specialization = await state.get_value('specialization')

    status_message = await message.answer('✨ Подбираем для вас самых лучших докторов...')
    await state.set_state(UserState.browse_doctors)

    doctors = await sheets.load_doctors()
    await asyncio.sleep(0.5)

    if city_name:
        doctors = [doctor for doctor in doctors if doctor.city_name == city_name]

    if specialization:
        doctors = [doctor for doctor in doctors if utils.match_specializations(specialization, doctor.specialization)]

    if not doctors:
        await state.clear()
        return await message.answer(
            '😔 К сожалению, по указанным параметрам не удалось найти подходящих специалистов. Попробуйте изменить город или специальность — я сразу подберу другие варианты.',
            reply_markup=InlineKeyboardBuilder()
            .button(text='Вернуться в начало', callback_data=StartFlowCallback())
            .adjust(1).as_markup()
        )

    await status_message.edit_text('⏳ Ещё совсем чуть-чуть...')
    await asyncio.sleep(0.5)

    doctors = await utils.rank_doctors(doctors, message.text)
    await state.update_data(doctors=doctors, current_index=0)
    await status_message.edit_text(
        f'✨ Всего для вас нашлось <b>{len(doctors)} докторов</b>.\n'
        'Специалисты специально отобраны нашей модерацией и отсортированы по релевантности.',
        reply_markup=InlineKeyboardBuilder()
        .button(text='Продолжить', callback_data=BrowseDoctorsCallback())
        .button(text='Вернуться в начало', callback_data=StartFlowCallback())
        .adjust(1).as_markup()
    )


@router.callback_query(UserState.browse_doctors, BrowseDoctorsCallback.filter())
async def browse_doctors(callback: CallbackQuery, callback_data: BrowseDoctorsCallback, state: FSMContext):
    doctors = await state.get_value('doctors')
    current_index = await state.get_value('current_index')

    current_index = (current_index + callback_data.direction) % len(doctors)
    await state.update_data(current_index=current_index)

    doctor = doctors[current_index]
    await callback.message.edit_text(
        doctor.display_text(),
        reply_markup=create_browse_doctors_keyboard(doctors)
    )


@plugin.setup()
def include_router(dispatcher: Dispatcher):
    dispatcher.include_router(router)
