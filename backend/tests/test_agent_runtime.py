from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.settings import Settings
from app.models import Message, Session, TrustRule
from app.services.approval_service import ApprovalService
from app.services.command_executor import CommandExecutor


async def create_session_record(
    session_maker: async_sessionmaker,
    settings: Settings,
) -> Session:
    async with session_maker() as db_session:
        session_record = Session(
            title='Runtime Session',
            model='deepseek-chat',
            status='idle',
            working_directory=str(settings.workspace_root),
            environment_json={},
        )
        db_session.add(session_record)
        await db_session.commit()
        await db_session.refresh(session_record)
        return session_record


@pytest.mark.asyncio
async def test_command_executor_persists_shell_state(
    app_settings: Settings,
    session_maker: async_sessionmaker,
) -> None:
    session_record = await create_session_record(session_maker, app_settings)
    executor = CommandExecutor(session_maker, app_settings)

    execution = await executor.execute(
        session_record.id,
        'export DEMO_FLAG=ready && mkdir -p sandbox && cd sandbox && pwd',
        None,
    )

    assert execution.exit_code == 0
    assert execution.cwd_after.endswith('/sandbox')
    assert 'sandbox' in execution.stdout

    async with session_maker() as db_session:
        persisted = (
            await db_session.execute(select(Session).where(Session.id == session_record.id))
        ).scalar_one()

    assert persisted.working_directory.endswith('/sandbox')
    assert persisted.environment_json['DEMO_FLAG'] == 'ready'


@pytest.mark.asyncio
async def test_approval_service_auto_approves_category_rule(
    app_settings: Settings,
    session_maker: async_sessionmaker,
) -> None:
    session_record = await create_session_record(session_maker, app_settings)

    async with session_maker() as db_session:
        message = Message(
            session_id=session_record.id,
            sequence=1,
            role='assistant',
            kind='tool_call',
            content='',
            tool_name='execute_command',
            tool_call_id='call-1',
            metadata_json={'arguments': {'command': 'ls'}},
        )
        rule = TrustRule(
            session_id=session_record.id,
            scope='category',
            risk_category='read',
            tool_name='execute_command',
        )
        db_session.add_all([message, rule])
        await db_session.commit()
        await db_session.refresh(message)

    approval_service = ApprovalService(session_maker)
    outcome = await approval_service.create_request(
        session_id=session_record.id,
        message_id=message.id,
        tool_call_id='call-1',
        tool_name='execute_command',
        proposed_command='ls -la',
        proposed_args_json={'command': 'ls -la'},
    )

    assert outcome.requires_user_input is False
    assert outcome.auto_approved is True
    assert outcome.confirmation.decision == 'approve'
    assert outcome.confirmation.approval_basis is not None
    assert 'category trust rule' in outcome.confirmation.approval_basis


@pytest.mark.asyncio
async def test_approval_service_blocks_dangerous_command(
    app_settings: Settings,
    session_maker: async_sessionmaker,
) -> None:
    session_record = await create_session_record(session_maker, app_settings)

    async with session_maker() as db_session:
        message = Message(
            session_id=session_record.id,
            sequence=1,
            role='assistant',
            kind='tool_call',
            content='',
            tool_name='execute_command',
            tool_call_id='call-2',
            metadata_json={'arguments': {'command': 'rm -rf /'}},
        )
        db_session.add(message)
        await db_session.commit()
        await db_session.refresh(message)

    approval_service = ApprovalService(session_maker)
    outcome = await approval_service.create_request(
        session_id=session_record.id,
        message_id=message.id,
        tool_call_id='call-2',
        tool_name='execute_command',
        proposed_command='rm -rf /',
        proposed_args_json={'command': 'rm -rf /'},
    )

    assert outcome.requires_user_input is False
    assert outcome.auto_approved is False
    assert outcome.confirmation.decision == 'blocked'
    assert outcome.confirmation.approval_basis == 'blocked_by_policy'