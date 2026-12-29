from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class AccountStates(StatesGroup):
    waiting_add_tag = State()
    waiting_verify_token = State()
    waiting_confirmed_date = State()


class QueryStates(StatesGroup):
    waiting_player_tag = State()
    waiting_clan_tag = State()
    waiting_compare_tag1 = State()
    waiting_compare_tag2 = State()
    waiting_search_player_name = State()
    waiting_search_clan_name = State()
    waiting_leader_clan_tag = State()
    waiting_war_clan_tag = State()
    waiting_warlog_clan_tag = State()
    waiting_capital_clan_tag = State()


class VillageStates(StatesGroup):
    waiting_manual_entry = State()
    waiting_builder_slot = State()
    waiting_export_json = State()


class DevStates(StatesGroup):
    waiting_goal_input = State()
    waiting_plan_item = State()


class MonitorStates(StatesGroup):
    waiting_target_tag = State()
    waiting_interval = State()


class StoreStates(StatesGroup):
    waiting_order_note = State()


class AdminStates(StatesGroup):
    waiting_broadcast_text = State()
    waiting_ban_user_id = State()
    waiting_sub_input = State()
    waiting_service_input = State()


class AIStates(StatesGroup):
    waiting_instruction = State()

