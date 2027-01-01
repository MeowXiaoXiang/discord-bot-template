from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import dotenv_values

from cogs import management as management_module
from cogs.management import ManagementCommand
from main import DiscordBot, _reply_to_interaction_error, bot
import main as main_module


class TemplateConfigurationTests(unittest.TestCase):
    def test_discovers_expected_extensions(self) -> None:
        names = bot.discover_extension_names()

        self.assertIn("basic", names)
        self.assertIn("management", names)
        self.assertNotIn("__init__", names)

    def test_extension_path_uses_discovered_allowlist(self) -> None:
        self.assertEqual(bot.extension_path("basic"), "cogs.basic")
        self.assertIsNone(bot.extension_path("../main"))
        self.assertIsNone(bot.extension_path("missing"))

    def test_privileged_intents_are_minimized(self) -> None:
        self.assertTrue(bot.intents.message_content)
        self.assertFalse(bot.intents.members)

    def test_direct_messages_do_not_receive_admin_access(self) -> None:
        interaction = SimpleNamespace(guild=None, user=object())

        self.assertFalse(ManagementCommand._is_admin(interaction))

    def test_empty_environment_value_with_comment_remains_empty(self) -> None:
        values = dotenv_values(stream=StringIO("MAINTAINER_ID= # optional\n"))

        self.assertEqual(values["MAINTAINER_ID"], "")


class InteractionErrorTests(unittest.IsolatedAsyncioTestCase):
    async def test_error_reply_uses_initial_response_or_followup(self) -> None:
        for responded in (False, True):
            with self.subTest(responded=responded):
                interaction = SimpleNamespace(
                    response=SimpleNamespace(
                        is_done=Mock(return_value=responded),
                        send_message=AsyncMock(),
                    ),
                    followup=SimpleNamespace(send=AsyncMock()),
                )
                await _reply_to_interaction_error(interaction, "command failed")
                if responded:
                    interaction.followup.send.assert_awaited_once_with(
                        "command failed", ephemeral=True
                    )
                    interaction.response.send_message.assert_not_awaited()
                else:
                    interaction.response.send_message.assert_awaited_once_with(
                        "command failed", ephemeral=True
                    )
                    interaction.followup.send.assert_not_awaited()


class ExtensionManagementTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.bot = SimpleNamespace(
            is_owner=AsyncMock(return_value=True),
            extension_path=bot.extension_path,
            management_extension=bot.management_extension,
            load_extension=AsyncMock(),
            unload_extension=AsyncMock(),
            reload_extension=AsyncMock(),
            tree=SimpleNamespace(sync=AsyncMock()),
        )
        self.cog = ManagementCommand(self.bot)
        self.interaction = SimpleNamespace(
            user=object(),
            response=SimpleNamespace(defer=AsyncMock()),
            edit_original_response=AsyncMock(),
        )

    async def test_non_owner_cannot_change_any_extensions(self) -> None:
        self.bot.is_owner.return_value = False
        for action in ("load", "unload", "reload"):
            await self.cog._extension_action(self.interaction, action, "basic")
        self.bot.load_extension.assert_not_awaited()
        self.bot.unload_extension.assert_not_awaited()
        self.bot.reload_extension.assert_not_awaited()
        self.bot.tree.sync.assert_not_awaited()

    async def test_successful_actions_acknowledge_then_mutate_then_sync(self) -> None:
        for action in ("load", "unload", "reload"):
            with self.subTest(action=action):
                events = []

                async def acknowledge(**kwargs):
                    events.append("defer")

                async def mutate(name):
                    events.append(name)

                async def sync():
                    events.append("sync")

                self.interaction.response.defer.side_effect = acknowledge
                getattr(self.bot, f"{action}_extension").side_effect = mutate
                self.bot.tree.sync.side_effect = sync
                await self.cog._extension_action(self.interaction, action, "basic")
                self.assertEqual(events, ["defer", "cogs.basic", "sync"])
                self.interaction.response.defer.assert_awaited_with(
                    ephemeral=True, thinking=True
                )
                embed = self.interaction.edit_original_response.call_args.kwargs["embed"]
                self.assertIn("已同步", embed.description)

    async def test_missing_extension_and_core_unload_do_not_mutate(self) -> None:
        await self.cog._extension_action(self.interaction, "load", "../main")
        await self.cog._extension_action(self.interaction, "unload", "management")
        self.bot.load_extension.assert_not_awaited()
        self.bot.unload_extension.assert_not_awaited()
        self.bot.tree.sync.assert_not_awaited()

    @patch.object(management_module, "logger")
    async def test_failed_actions_do_not_sync(self, mocked_logger) -> None:
        cases = (
            ("load", commands.ExtensionAlreadyLoaded("cogs.basic")),
            ("unload", commands.ExtensionNotLoaded("cogs.basic")),
            ("reload", RuntimeError("setup failed")),
        )
        for action, error in cases:
            with self.subTest(action=action):
                getattr(self.bot, f"{action}_extension").side_effect = error
                await self.cog._extension_action(self.interaction, action, "basic")
                self.bot.tree.sync.assert_not_awaited()
        mocked_logger.opt.assert_called()

    @patch.object(management_module, "logger")
    async def test_sync_failure_reports_that_extension_already_changed(
        self, mocked_logger
    ) -> None:
        self.bot.tree.sync.side_effect = RuntimeError("sync unavailable")
        await self.cog._extension_action(self.interaction, "load", "basic")
        self.bot.load_extension.assert_awaited_once_with("cogs.basic")
        embed = self.interaction.edit_original_response.call_args.kwargs["embed"]
        self.assertIn("已載入模組，但同步失敗", embed.title)
        self.assertIn("本機狀態已變更", embed.description)
        mocked_logger.opt.assert_called()

    async def test_example_extensions_register_commands_offline(self) -> None:
        async with DiscordBot() as instance:
            for name in instance.discover_extension_names():
                await instance.load_extension(instance.extension_path(name))
            self.assertIn("ping", instance.all_commands)
            self.assertIsNotNone(instance.tree.get_command("ping_slash"))
            self.assertIsNotNone(instance.tree.get_command("ping_hybrid"))
            self.assertIsNotNone(instance.tree.get_command("載入模組"))
            await instance.unload_extension("cogs.basic")
            self.assertIsNone(instance.tree.get_command("ping_slash"))


class ArchiveRegressionTests(unittest.IsolatedAsyncioTestCase):
    @patch.dict("os.environ", {"MAINTAINER_ID": ""})
    async def test_startup_failure_never_syncs_partial_command_tree(self) -> None:
        instance = SimpleNamespace(
            application=SimpleNamespace(owner=SimpleNamespace(id=1), team=None),
            management_extension="cogs.management",
            discover_extension_names=lambda: ("basic", "management"),
            extension_path=bot.extension_path,
            load_extension=AsyncMock(side_effect=[None, RuntimeError("broken extension")]),
            tree=SimpleNamespace(sync=AsyncMock()),
        )
        with patch.object(main_module, "logger"), self.assertRaisesRegex(RuntimeError, "broken extension"):
            await DiscordBot.setup_hook(instance)
        instance.tree.sync.assert_not_awaited()

    async def test_help_paginates_without_losing_command_names(self) -> None:
        help_command = main_module.CustomHelpCommand()
        help_command.context = SimpleNamespace(clean_prefix="!", me=None)
        destination = SimpleNamespace(send=AsyncMock())
        help_command.get_destination = Mock(return_value=destination)
        help_command.filter_commands = AsyncMock(side_effect=lambda items, **kwargs: items)
        mapping = {}
        names = []
        for index in range(30):
            name = f"command_{index}"
            names.append(name)
            mapping[Mock(qualified_name=f"Cog {index}")] = [
                SimpleNamespace(name=name, short_doc="說明" * 450)
            ]
        await help_command.send_bot_help(mapping)
        embeds = [call.kwargs["embed"] for call in destination.send.await_args_list]
        self.assertGreater(len(embeds), 1)
        combined = "".join(field.value for embed in embeds for field in embed.fields)
        for name in names:
            self.assertIn(f"`!{name}`", combined)
        for embed in embeds:
            self.assertLessEqual(len(embed), 6000)
            self.assertLessEqual(len(embed.fields), 25)
            self.assertTrue(all(len(field.value) <= 1024 for field in embed.fields))

    async def test_error_report_obeys_combined_embed_limit(self) -> None:
        embed = discord.Embed(description="x" * 4096)
        embed.set_author(name="a" * 256)
        for name in ("details", "channel"):
            embed.add_field(name=name, value="v" * 1024)
        maintainer = SimpleNamespace(send=AsyncMock())
        with patch.object(main_module, "_get_maintainer", AsyncMock(return_value=maintainer)):
            await main_module._send_error_to_maintainer(embed)
        sent = maintainer.send.await_args.kwargs["embed"]
        self.assertLessEqual(len(sent), 6000)
        self.assertEqual(len(sent.fields[0].value), 1024)

    async def test_help_paginates_at_field_count_limit(self) -> None:
        help_command = main_module.CustomHelpCommand()
        help_command.context = SimpleNamespace(clean_prefix="!", me=None)
        destination = SimpleNamespace(send=AsyncMock())
        help_command.get_destination = Mock(return_value=destination)
        help_command.filter_commands = AsyncMock(side_effect=lambda items, **kwargs: items)
        mapping = {
            Mock(qualified_name=f"Cog {index}"): [SimpleNamespace(name=f"c{index}", short_doc="")]
            for index in range(30)
        }
        await help_command.send_bot_help(mapping)
        embeds = [call.kwargs["embed"] for call in destination.send.await_args_list]
        self.assertEqual([len(embed.fields) for embed in embeds], [25, 5])

    def test_configured_logs_do_not_dump_local_variables(self) -> None:
        def fail(value):
            raise RuntimeError("synthetic failure")

        secret = "SYNTHETIC_PRIVATE_VALUE_123"
        console = StringIO()
        with TemporaryDirectory() as directory:
            with patch.object(main_module, "BASE_DIR", Path(directory)), patch.object(main_module.sys, "stdout", console):
                main_module.set_logger()
                try:
                    try:
                        fail(secret)
                    except RuntimeError as error:
                        main_module.logger.opt(exception=error).error("test exception")
                finally:
                    main_module.logger.remove()
            log = (Path(directory) / "logs" / "system.log").read_text(encoding="utf-8")
            for output in (console.getvalue(), log):
                self.assertIn("synthetic failure", output)
                self.assertNotIn(secret, output)

    async def test_prefix_input_errors_reply_without_mentioning(self) -> None:
        ctx = SimpleNamespace(command=None, cog=None, send=AsyncMock())
        await main_module.on_command_error(ctx, commands.BadArgument("invalid input"))
        self.assertEqual(ctx.send.await_args.args, ("invalid input",))
        self.assertFalse(ctx.send.await_args.kwargs["allowed_mentions"].everyone)

    async def test_local_prefix_handler_prevents_duplicate_report(self) -> None:
        ctx = SimpleNamespace(command=Mock(), cog=None, send=AsyncMock())
        ctx.command.has_error_handler.return_value = True
        with patch.object(main_module, "_send_error_to_maintainer", AsyncMock()) as report:
            await main_module.on_command_error(ctx, commands.CommandError("handled"))
        ctx.send.assert_not_awaited()
        report.assert_not_awaited()

    async def test_local_slash_handler_prevents_duplicate_reply(self) -> None:
        @app_commands.command()
        async def example(interaction: discord.Interaction):
            pass

        @example.error
        async def handled(interaction, error):
            pass

        interaction = SimpleNamespace(command=example)
        with patch.object(main_module, "_reply_to_interaction_error", AsyncMock()) as reply:
            await main_module.on_app_command_error(interaction, app_commands.AppCommandError("handled"))
        reply.assert_not_awaited()

    async def test_status_distinguishes_readiness_from_rate_limit(self) -> None:
        instance = SimpleNamespace(
            latency=0.1, commands=[], tree=SimpleNamespace(get_commands=lambda: []),
            is_closed=lambda: False, is_ready=lambda: False, is_ws_ratelimited=lambda: False,
            extensions={}, discover_extension_names=lambda: (), user=None,
        )
        cog = ManagementCommand(instance)
        interaction = SimpleNamespace(response=SimpleNamespace(send_message=AsyncMock()))
        with patch.object(cog, "_require_admin", AsyncMock(return_value=True)):
            await cog.status.callback(cog, interaction)
        fields = {field.name: field.value for field in interaction.response.send_message.await_args.kwargs["embed"].fields}
        self.assertEqual(fields["WebSocket"], "尚未就緒")
        self.assertEqual(fields["Gateway 限流"], "未受限")


if __name__ == "__main__":
    unittest.main()
