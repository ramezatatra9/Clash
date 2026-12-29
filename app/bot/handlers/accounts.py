from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.helpers import coc_error_text, fetch_and_index_player, safe_edit_or_send
from app.bot.keyboards import account_detail_kb, accounts_menu_kb, cancel_kb
from app.bot.states import AccountStates
from app.core.exceptions import QuotaExceededError
from app.core.security import esc, normalize_tag
from app.db.models import PlayerAccount, User
from app.db.repositories import (
    add_or_update_account,
    delete_user_account,
    list_user_accounts,
    switch_active_account,
)
from app.i18n import t
from app.services.coc_api import CoCApiClient

router = Router(name="accounts")


@router.callback_query(F.data == "acc:menu")
async def cb_accounts_menu(
    call: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User, lang: str
) -> None:
    await state.clear()
    accounts = await list_user_accounts(session, db_user.id)
    if lang == "ar":
        text = (
            f"1️⃣ <b>حساباتي المسجلة ({len(accounts)})</b>\n\n"
            "يمكنك ربط عدة حسابات والتبديل بينها ومقارنتها وتتبع تطوير كل قرية بشكل مستقل.\n"
            "<i>لا يطلب البوت أي كلمات مرور أو بريد إلكتروني أو رموز Supercell ID.</i>"
        )
    else:
        text = (
            f"1️⃣ <b>My Registered Accounts ({len(accounts)})</b>\n\n"
            "Register multiple tags, switch between them, compare stats, and track each village independently.\n"
            "<i>This bot never asks for passwords, emails, or Supercell ID tokens.</i>"
        )
    await safe_edit_or_send(call, text, reply_markup=accounts_menu_kb(accounts, db_user.active_player_tag, lang))


@router.callback_query(F.data == "acc:add")
async def cb_add_account(call: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(AccountStates.waiting_add_tag)
    await safe_edit_or_send(call, t("prompt_player_tag", lang), reply_markup=cancel_kb(lang, back_cb="acc:menu"))


@router.message(AccountStates.waiting_add_tag)
async def msg_add_account(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    coc: CoCApiClient,
    lang: str,
) -> None:
    raw = (message.text or "").strip()
    try:
        tag = normalize_tag(raw)
        summary, _ = await fetch_and_index_player(session, coc, tag)
        await add_or_update_account(session, db_user, summary, make_active=True)
    except QuotaExceededError as exc:
        await state.clear()
        await message.answer(t("err_quota", lang, limit=str(exc)))
        return
    except Exception as exc:
        await message.answer(coc_error_text(exc, lang), reply_markup=cancel_kb(lang, back_cb="acc:menu"))
        return

    await state.clear()
    accounts = await list_user_accounts(session, db_user.id)
    done = (
        f"✅ تمت إضافة الحساب <b>{esc(summary.name)}</b> (<code>{esc(summary.tag)}</code>) وتعيينه كحساب نشط."
        if lang == "ar"
        else f"✅ Added <b>{esc(summary.name)}</b> (<code>{esc(summary.tag)}</code>) and set it as active."
    )
    await message.answer(done, reply_markup=accounts_menu_kb(accounts, db_user.active_player_tag, lang))


@router.callback_query(F.data.startswith("acc:view:"))
async def cb_view_account(
    call: CallbackQuery, session: AsyncSession, db_user: User, lang: str
) -> None:
    tag = call.data.split(":", 2)[2]
    res = await session.execute(
        select(PlayerAccount).where(PlayerAccount.user_id == db_user.id, PlayerAccount.player_tag == tag)
    )
    acc = res.scalar_one_or_none()
    if acc is None:
        await cb_accounts_menu(call, None, session, db_user, lang)  # type: ignore[arg-type]
        return
    is_active = acc.player_tag == db_user.active_player_tag
    ver_txt = ("🛡️ موثق" if acc.is_verified else "غير موثق") if lang == "ar" else ("🛡️ Verified" if acc.is_verified else "Unverified")
    text = (
        f"👤 <b>{esc(acc.alias or acc.cached_name or acc.player_tag)}</b>\n"
        f"🏷️ Tag: <code>{esc(acc.player_tag)}</code>\n"
        f"🏰 TH: {acc.cached_th or '?'} | 🛡️ Clan: {esc(acc.cached_clan_name or '—')}\n"
        f"🔐 {ver_txt}"
    )
    await safe_edit_or_send(call, text, reply_markup=account_detail_kb(acc.player_tag, is_active, lang))


@router.callback_query(F.data.startswith("acc:switch:"))
async def cb_switch_account(
    call: CallbackQuery, session: AsyncSession, db_user: User, lang: str
) -> None:
    tag = call.data.split(":", 2)[2]
    await switch_active_account(session, db_user, tag)
    accounts = await list_user_accounts(session, db_user.id)
    await safe_edit_or_send(
        call,
        t("saved", lang),
        reply_markup=accounts_menu_kb(accounts, db_user.active_player_tag, lang),
    )


@router.callback_query(F.data.startswith("acc:del:"))
async def cb_delete_account(
    call: CallbackQuery, session: AsyncSession, db_user: User, lang: str
) -> None:
    tag = call.data.split(":", 2)[2]
    await delete_user_account(session, db_user, tag)
    accounts = await list_user_accounts(session, db_user.id)
    await safe_edit_or_send(
        call,
        t("deleted", lang),
        reply_markup=accounts_menu_kb(accounts, db_user.active_player_tag, lang),
    )


@router.callback_query(F.data.startswith("acc:verify:"))
async def cb_verify_prompt(call: CallbackQuery, state: FSMContext, lang: str) -> None:
    tag = call.data.split(":", 2)[2]
    await state.set_state(AccountStates.waiting_verify_token)
    await state.update_data(verify_tag=tag)
    prompt = (
        f"🛡️ <b>توثيق ملكية {esc(tag)} (اختياري)</b>\n\n"
        "يمكنك استخدام <b>API Token لمرة واحدة</b> من داخل اللعبة:\n"
        "الإعدادات ← إعدادات إضافية ← API Token.\n\n"
        "<i>يُرسل للتحقق الرسمي فقط ولا يتم تخزينه إطلاقاً.</i>"
        if lang == "ar"
        else f"🛡️ <b>Optional Ownership Verification for {esc(tag)}</b>\n\n"
        "Send your one-time in-game <b>API Token</b> from:\n"
        "Settings → More Settings → API Token.\n\n"
        "<i>Used once against the official verify endpoint and never stored.</i>"
    )
    await safe_edit_or_send(call, prompt, reply_markup=cancel_kb(lang, back_cb="acc:menu"))


@router.message(AccountStates.waiting_verify_token)
async def msg_verify_token(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    coc: CoCApiClient,
    lang: str,
) -> None:
    data = await state.get_data()
    tag = data.get("verify_tag")
    token = (message.text or "").strip()
    # Delete the user's message containing the one-time token if possible
    try:
        await message.delete()
    except Exception:
        pass
    await state.clear()

    if not tag or not token:
        return
    try:
        resp = await coc.verify_player_token(tag, token)
        status = resp.data.get("status")
        if status == "ok":
            res = await session.execute(
                select(PlayerAccount).where(
                    PlayerAccount.user_id == db_user.id, PlayerAccount.player_tag == tag
                )
            )
            acc = res.scalar_one_or_none()
            if acc:
                acc.is_verified = True
                await session.commit()
            msg = "✅ تم توثيق ملكية الحساب بنجاح عبر API الرسمي!" if lang == "ar" else "✅ Ownership verified via official API!"
        else:
            msg = "⚠️ الرمز غير صالح أو منتهي الصلاحية." if lang == "ar" else "⚠️ Token invalid or expired."
    except Exception as exc:
        msg = coc_error_text(exc, lang)

    accounts = await list_user_accounts(session, db_user.id)
    await message.answer(msg, reply_markup=accounts_menu_kb(accounts, db_user.active_player_tag, lang))
