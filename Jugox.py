import discord
from discord.ext import commands
from collections import defaultdict
from datetime import datetime
import asyncio
import re
import time
import os
import yt_dlp
import aiohttp
import random
from pystyle import Colors, Colorate, Center
from threading import Thread
from flask import Flask

app = Flask('')

@app.route('/')
def home():
    return "Yoru"

def run_web_server():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_web_server)
    t.daemon = True
    t.start()

if os.environ.get("RENDER") is None:
    os.system('cls' if os.name == 'nt' else 'clear')

def clear():
    if os.environ.get("RENDER") is None:
        os.system('cls' if os.name == 'nt' else 'clear')

def get_time():
    return time.strftime("%H:%M:%S")

def gradient_print(text):
    print(Colorate.Horizontal(Colors.green_to_blue, text))

ascii_art = """
              ..
              @L                                 u.      .u    .     x.    .
            9888i   .dL   ...ue888b   .d88B :@8c   .@88k  z88u
            `Y888k:*888.  888R Y888r ="8888f8888r ~"8888 ^8888
              888E  888I  888R I888>   4888>'88"     8888  888R
              888E  888I  888R I888>   4888> '       8888  888R
              888E  888I u8888cJ888   .d888L .+      8888 ,888B .
             x888N><888'  "*888*P"    ^"8888*"       "8888Y 8888"
              "88"  888   'Y"             "Y"          `Y"   'YP
                    88F                                              u/
                   98"
                 ./"
                ~`
"""

clear()
gradient_print(Center.XCenter(ascii_art))

token = os.environ.get("TOKEN")

if not token:
    raise ValueError("TOKEN environment variable not found!")

intents = discord.Intents.all()
Yoru = commands.Bot(command_prefix=";", intents=intents)

RED  = 0xe70000
GRAY = 0x292828

antinuke_settings = {
    "enabled": False,
    "channel_create": False,
    "channel_delete": False,
    "role_create": False,
    "role_delete": False,
    "rename_channel": False,
    "create_webhook": False,
    "everyone_here": False,
    "integration_bot": False,
    "ban": False,
    "guild": False,
    "purgelink": False,
}
whitelisted_users = set()
log_channels = {}
jailed_members = {}
j2c_lobby = {}
j2c_ctrl_channels = {}
temp_voice_channels = {}
vc_blacklists = defaultdict(set)
music_queues = defaultdict(list)
music_now_playing = {}
music_volume = defaultdict(lambda: 0.5)
music_loop = defaultdict(lambda: False)
backup_data = {}

YTDL_OPTIONS = {
    "format": "bestaudio/best",
    "quiet": True,
    "no_warnings": True,
    "default_search": "ytsearch",
    "source_address": "0.0.0.0",
    "noplaylist": False,
    "extract_flat": "in_playlist",
    "ignoreerrors": True,
}
YTDL_SINGLE = {
    "format": "bestaudio[ext=webm]/bestaudio/best",
    "quiet": True,
    "no_warnings": True,
    "source_address": "0.0.0.0",
    "ignoreerrors": True,
    "noplaylist": True,
}
FFMPEG_OPTIONS = {
    "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
    "options": "-vn -bufsize 512k",
}

def E(description, color=GRAY):
    return discord.Embed(description=description, color=color)

def is_owner_or_admin():
    async def predicate(ctx):
        if ctx.guild is None:
            return False
        if ctx.author.id == ctx.guild.owner_id:
            return True
        if ctx.author.guild_permissions.administrator:
            return True
        await ctx.send(embed=E("You need **Administrator** permission or be the server owner.", RED))
        return False
    return commands.check(predicate)

async def get_audit_entry(guild, action, delay=0.5):
    await asyncio.sleep(delay)
    try:
        async for entry in guild.audit_logs(action=action, limit=1):
            return entry
    except discord.Forbidden:
        pass
    return None

async def safe_ban(guild, user, reason="Antinuke"):
    try:
        await guild.ban(user, reason=reason, delete_message_days=0)
    except (discord.Forbidden, discord.HTTPException):
        pass

async def safe_unban(guild, user):
    try:
        await guild.unban(user)
    except (discord.Forbidden, discord.HTTPException):
        pass

def is_protected(user_id):
    return user_id == Yoru.user.id or user_id in whitelisted_users

async def send_log(guild, embed):
    channel_id = log_channels.get(guild.id)
    if not channel_id:
        return
    channel = guild.get_channel(channel_id)
    if channel:
        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            pass

async def antinuke_log(guild, action, moderator, target):
    now = datetime.now().strftime("%I:%M:%S %p")
    embed = discord.Embed(color=RED)
    embed.add_field(name="Member Banned", value=(
        f"**User:** {target} ({target.id})\n"
        f"**Moderator:** {moderator} ({moderator.id})\n"
        f"**Reason:** Antinuke: {action}\n"
        f"**Time:** {now}"
    ), inline=False)
    await send_log(guild, embed)

async def mod_log(guild, title, color, **fields):
    now = datetime.now().strftime("%I:%M:%S %p")
    embed = discord.Embed(color=color)
    value = "\n".join(f"**{k}:** {v}" for k, v in fields.items())
    value += f"\n**Time:** {now}"
    embed.add_field(name=title, value=value, inline=False)
    await send_log(guild, embed)

async def update_ctrl_panel(guild_id):
    ctrl_id = j2c_ctrl_channels.get(guild_id)
    if not ctrl_id:
        return
    guild = Yoru.get_guild(guild_id)
    if not guild:
        return
    ctrl_ch = guild.get_channel(ctrl_id)
    if not ctrl_ch:
        return
    try:
        async for msg in ctrl_ch.history(limit=10):
            if msg.author == guild.me:
                await msg.delete()
    except discord.HTTPException:
        pass
    embed = discord.Embed(title="Voice Channel Control Panel", color=GRAY)
    embed.description = (
        "» **Rename** — change your channel name\n"
        "» **Lock / Unlock** — prevent others from joining\n"
        "» **Kick** — remove a user from your channel\n"
        "» **Limit** — set a user limit\n"
        "» **Blacklist** — ban a user from your channel\n"
        "» **Transfer** — give ownership to someone else\n\n"
        "*Only the channel owner can use these controls.*"
    )
    view = VCControlView()
    await ctrl_ch.send(embed=embed, view=view)

class VCControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def _get_owner_vc(self, interaction):
        guild = interaction.guild
        member = interaction.user
        for vc_id, owner_id in list(temp_voice_channels.items()):
            if owner_id == member.id:
                vc = guild.get_channel(vc_id)
                if vc:
                    return vc
        await interaction.response.send_message("You don't own a temp voice channel.", ephemeral=True)
        return None

    @discord.ui.button(label="Rename", style=discord.ButtonStyle.secondary, custom_id="vc_rename")
    async def rename_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = await self._get_owner_vc(interaction)
        if not vc:
            return
        await interaction.response.send_modal(VCRenameModal(vc))

    @discord.ui.button(label="Lock", style=discord.ButtonStyle.secondary, custom_id="vc_lock")
    async def lock_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = await self._get_owner_vc(interaction)
        if not vc:
            return
        current = vc.overwrites_for(interaction.guild.default_role).connect
        new_val = False if current is not False else True
        await vc.set_permissions(interaction.guild.default_role, connect=new_val)
        state = "Locked" if new_val is False else "Unlocked"
        await interaction.response.send_message(f"Channel **{state}**.", ephemeral=True)

    @discord.ui.button(label="Kick", style=discord.ButtonStyle.danger, custom_id="vc_kick")
    async def kick_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = await self._get_owner_vc(interaction)
        if not vc:
            return
        members = [m for m in vc.members if m != interaction.user]
        if not members:
            await interaction.response.send_message("No one else in your channel.", ephemeral=True)
            return
        opts = [discord.SelectOption(label=m.display_name, value=str(m.id)) for m in members]
        await interaction.response.send_message(
            embed=E("Select a member to kick:"),
            view=VCSelectView(opts, "kick", vc),
            ephemeral=True
        )

    @discord.ui.button(label="Limit", style=discord.ButtonStyle.secondary, custom_id="vc_limit")
    async def limit_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = await self._get_owner_vc(interaction)
        if not vc:
            return
        await interaction.response.send_modal(VCLimitModal(vc))

    @discord.ui.button(label="Blacklist", style=discord.ButtonStyle.danger, custom_id="vc_blacklist")
    async def blacklist_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = await self._get_owner_vc(interaction)
        if not vc:
            return
        members = [m for m in vc.members if m != interaction.user]
        if not members:
            await interaction.response.send_message("No one else in your channel.", ephemeral=True)
            return
        opts = [discord.SelectOption(label=m.display_name, value=str(m.id)) for m in members]
        await interaction.response.send_message(
            embed=E("Select a member to blacklist:"),
            view=VCSelectView(opts, "blacklist", vc),
            ephemeral=True
        )

    @discord.ui.button(label="Transfer", style=discord.ButtonStyle.primary, custom_id="vc_transfer")
    async def transfer_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = await self._get_owner_vc(interaction)
        if not vc:
            return
        members = [m for m in vc.members if m != interaction.user]
        if not members:
            await interaction.response.send_message("No one else in your channel.", ephemeral=True)
            return
        opts = [discord.SelectOption(label=m.display_name, value=str(m.id)) for m in members]
        await interaction.response.send_message(
            embed=E("Select a member to transfer ownership to:"),
            view=VCSelectView(opts, "transfer", vc),
            ephemeral=True
        )

class VCSelectView(discord.ui.View):
    def __init__(self, options, action, vc):
        super().__init__(timeout=30)
        self.action = action
        self.vc = vc
        select = discord.ui.Select(placeholder="Select a member...", options=options)
        select.callback = self.on_select
        self.add_item(select)

    async def on_select(self, interaction: discord.Interaction):
        member_id = int(self.children[0].values[0])
        member = interaction.guild.get_member(member_id)
        if not member:
            await interaction.response.send_message("Member not found.", ephemeral=True)
            return
        if self.action == "kick":
            try:
                await member.move_to(None)
                await interaction.response.send_message(f"Kicked {member.display_name} from your channel.", ephemeral=True)
            except discord.HTTPException:
                await interaction.response.send_message("Failed to kick.", ephemeral=True)
        elif self.action == "blacklist":
            vc_blacklists[self.vc.id].add(member_id)
            await self.vc.set_permissions(member, connect=False)
            try:
                await member.move_to(None)
            except discord.HTTPException:
                pass
            await interaction.response.send_message(f"Blacklisted {member.display_name}.", ephemeral=True)
        elif self.action == "transfer":
            old_owner = interaction.user
            temp_voice_channels[self.vc.id] = member_id
            await self.vc.set_permissions(old_owner, overwrite=None)
            await self.vc.set_permissions(member, connect=True, manage_channels=True, move_members=True, mute_members=True)
            await interaction.response.send_message(f"Transferred ownership to {member.display_name}.", ephemeral=True)

class VCRenameModal(discord.ui.Modal, title="Rename Channel"):
    def __init__(self, vc):
        super().__init__()
        self.vc = vc
        self.name_input = discord.ui.TextInput(label="New Channel Name", placeholder="Enter a name...", max_length=100)
        self.add_item(self.name_input)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            await self.vc.edit(name=self.name_input.value)
            await interaction.response.send_message(f"Renamed to **{self.name_input.value}**.", ephemeral=True)
        except discord.HTTPException:
            await interaction.response.send_message("Failed to rename.", ephemeral=True)

class VCLimitModal(discord.ui.Modal, title="Set User Limit"):
    def __init__(self, vc):
        super().__init__()
        self.vc = vc
        self.limit_input = discord.ui.TextInput(label="User Limit (0 = unlimited)", placeholder="0-99", max_length=2)
        self.add_item(self.limit_input)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            limit = int(self.limit_input.value)
            if not (0 <= limit <= 99):
                raise ValueError
            await self.vc.edit(user_limit=limit)
            msg = f"Limit set to **{limit}**." if limit > 0 else "Limit removed."
            await interaction.response.send_message(msg, ephemeral=True)
        except ValueError:
            await interaction.response.send_message("Enter a number between 0 and 99.", ephemeral=True)
        except discord.HTTPException:
            await interaction.response.send_message("Failed to set limit.", ephemeral=True)

@Yoru.command(name="setup")
@is_owner_or_admin()
async def setup_antinuke(ctx):
    for key in antinuke_settings:
        antinuke_settings[key] = True

    overwrites_hidden = {
        ctx.guild.default_role: discord.PermissionOverwrite(read_messages=False),
        ctx.guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True),
    }
    log_ch = await ctx.guild.create_text_channel("yoru-logs", overwrites=overwrites_hidden)
    log_channels[ctx.guild.id] = log_ch.id

    j2c_cat = discord.utils.get(ctx.guild.categories, name="Temp Voice")
    if not j2c_cat:
        j2c_cat = await ctx.guild.create_category("Temp Voice")

    overwrites_ctrl = {
        ctx.guild.default_role: discord.PermissionOverwrite(read_messages=True, send_messages=False),
        ctx.guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True),
    }
    ctrl_ch = await ctx.guild.create_text_channel("ctrl", category=j2c_cat, overwrites=overwrites_ctrl)
    j2c_ctrl_channels[ctx.guild.id] = ctrl_ch.id

    lobby_vc = await ctx.guild.create_voice_channel("Join to Create", category=j2c_cat)
    j2c_lobby[ctx.guild.id] = lobby_vc.id

    await update_ctrl_panel(ctx.guild.id)

    embed = discord.Embed(title="Setup Complete", color=GRAY, description=(
        f"All protection modules enabled.\n"
        f"Log channel: {log_ch.mention}\n"
        f"J2C lobby: **{lobby_vc.name}**\n"
        f"VC control panel: {ctrl_ch.mention}"
    ))
    await ctx.send(embed=embed)

@Yoru.group(name="antinuke", invoke_without_command=True)
async def antinuke_group(ctx):
    embed = discord.Embed(title="Antinuke", color=GRAY)
    embed.add_field(name="Global", value="`;antinuke enable`\n`;antinuke disable`\n`;antinuke status`", inline=False)
    embed.add_field(
        name="Modules — `;cmdx <module> <on/off>`",
        value=(
            "`channel-create` `channel-delete` `role-create` `role-delete`\n"
            "`rename-channel` `create-webhook` `everyone-here` `integration-bot`\n"
            "`ban` `guild` `purgelink`"
        ),
        inline=False,
    )
    await ctx.send(embed=embed)

@antinuke_group.command(name="enable")
@is_owner_or_admin()
async def antinuke_enable(ctx):
    antinuke_settings["enabled"] = True
    await ctx.send(embed=E("Antinuke enabled."))

@antinuke_group.command(name="disable")
@is_owner_or_admin()
async def antinuke_disable(ctx):
    antinuke_settings["enabled"] = False
    await ctx.send(embed=E("Antinuke disabled."))

@antinuke_group.command(name="status")
async def antinuke_status(ctx):
    embed = discord.Embed(title="Antinuke Status", color=GRAY)
    global_on = antinuke_settings["enabled"]
    embed.add_field(name="Global", value="Enabled" if global_on else "Disabled", inline=False)
    module_lines = []
    for feature, value in antinuke_settings.items():
        if feature == "enabled":
            continue
        label = feature.replace("_", "-")
        icon = "✅" if value else "❌"
        module_lines.append(f"{icon} `{label}`")
    mid = (len(module_lines) + 1) // 2
    embed.add_field(name="Modules", value="\n".join(module_lines[:mid]), inline=True)
    embed.add_field(name="\u200b", value="\n".join(module_lines[mid:]), inline=True)
    await ctx.send(embed=embed)

MODULE_MAP = {
    "channel-create":  "channel_create",
    "channel-delete":  "channel_delete",
    "role-create":     "role_create",
    "role-delete":     "role_delete",
    "rename-channel":  "rename_channel",
    "create-webhook":  "create_webhook",
    "everyone-here":   "everyone_here",
    "integration-bot": "integration_bot",
    "ban":             "ban",
    "guild":           "guild",
    "purgelink":       "purgelink",
}

@Yoru.command(name="cmdx")
@is_owner_or_admin()
async def cmdx(ctx, module: str = None, toggle: str = None):
    if module is None or toggle is None:
        lines = "\n".join(f"• `{k}`" for k in MODULE_MAP)
        embed = discord.Embed(title="Cmdx — Module Toggle", description=f"**Usage:** `;cmdx <module> <on/off>`\n\n**Modules:**\n{lines}", color=GRAY)
        await ctx.send(embed=embed)
        return
    key = MODULE_MAP.get(module.lower())
    if key is None:
        await ctx.send(embed=E(f"Unknown module `{module}`.", RED))
        return
    if toggle.lower() in ("on", "true", "enable", "1"):
        antinuke_settings[key] = True
        state = "enabled"
    elif toggle.lower() in ("off", "false", "disable", "0"):
        antinuke_settings[key] = False
        state = "disabled"
    else:
        await ctx.send(embed=E("Toggle must be `on` or `off`.", RED))
        return
    await ctx.send(embed=E(f"Module `{module}` **{state}**."))

@Yoru.group(name="whitelist", invoke_without_command=True)
async def whitelist(ctx):
    embed = discord.Embed(title="Whitelist", description="`;whitelist add <@user>`\n`;whitelist remove <@user>`\n`;whitelist show`", color=GRAY)
    await ctx.send(embed=embed)

@whitelist.command(name="add")
@is_owner_or_admin()
async def whitelist_add(ctx, user: discord.User):
    whitelisted_users.add(user.id)
    await ctx.send(embed=E(f"Added {user.mention} to whitelist."))

@whitelist.command(name="remove")
@is_owner_or_admin()
async def whitelist_remove(ctx, user: discord.User):
    whitelisted_users.discard(user.id)
    await ctx.send(embed=E(f"Removed {user.mention} from whitelist."))

@whitelist.command(name="show")
async def whitelist_show(ctx):
    if not whitelisted_users:
        await ctx.send(embed=E("No whitelisted users."))
        return
    mentions = [f"<@{uid}>" for uid in whitelisted_users]
    embed = discord.Embed(title=f"Whitelisted Users ({len(mentions)})", description="\n".join(mentions), color=GRAY)
    await ctx.send(embed=embed)

@Yoru.command(name="multiwhitelist")
@is_owner_or_admin()
async def multiwhitelist(ctx, action: str, *users: discord.User):
    if not users:
        await ctx.send(embed=E("Specify at least one user.", RED))
        return
    action = action.lower()
    if action == "add":
        for user in users:
            whitelisted_users.add(user.id)
        await ctx.send(embed=E(f"Added **{len(users)}** user(s) to whitelist."))
    elif action == "remove":
        for user in users:
            whitelisted_users.discard(user.id)
        await ctx.send(embed=E(f"Removed **{len(users)}** user(s) from whitelist."))
    else:
        await ctx.send(embed=E("Action must be `add` or `remove`.", RED))

@Yoru.command(name="ban")
@commands.has_permissions(ban_members=True)
async def ban(ctx, member: discord.Member = None, *, reason: str = "No reason provided"):
    if member is None:
        await ctx.send(embed=E("Mention a user to ban.", RED))
        return
    if member.id == ctx.guild.owner_id:
        await ctx.send(embed=E("You cannot ban the server owner.", RED))
        return
    if member.top_role >= ctx.me.top_role:
        await ctx.send(embed=E("My role is not high enough to ban that member.", RED))
        return
    if member.top_role >= ctx.author.top_role and ctx.author.id != ctx.guild.owner_id:
        await ctx.send(embed=E("You can't ban someone with an equal or higher role.", RED))
        return
    await member.ban(reason=reason)
    await ctx.send(embed=E(f"Banned {member.mention} — {reason}"))
    await mod_log(ctx.guild, "Member Banned", RED,
        User=f"{member} ({member.id})",
        Moderator=f"{ctx.author} ({ctx.author.id})",
        Reason=reason)

@Yoru.command(name="unban")
@commands.has_permissions(ban_members=True)
async def unban(ctx, user_id: int):
    try:
        user = await Yoru.fetch_user(user_id)
        await ctx.guild.unban(user)
        await ctx.send(embed=E(f"Unbanned {user.mention}."))
        await mod_log(ctx.guild, "Member Unbanned", GRAY,
            User=f"{user} ({user.id})",
            Moderator=f"{ctx.author} ({ctx.author.id})")
    except discord.NotFound:
        await ctx.send(embed=E("User not found or not banned.", RED))

@Yoru.command(name="kick")
@commands.has_permissions(kick_members=True)
async def kick(ctx, member: discord.Member = None, *, reason: str = "No reason provided"):
    if member is None:
        await ctx.send(embed=E("Mention a user to kick.", RED))
        return
    await member.kick(reason=reason)
    await ctx.send(embed=E(f"Kicked {member.mention} — {reason}"))
    await mod_log(ctx.guild, "Member Kicked", 0xe67e22,
        User=f"{member} ({member.id})",
        Moderator=f"{ctx.author} ({ctx.author.id})",
        Reason=reason)

@Yoru.command(name="jail")
@commands.has_permissions(manage_roles=True)
async def jail(ctx, member: discord.Member = None, *, reason: str = "No reason provided"):
    if member is None:
        await ctx.send(embed=E("Mention a user to jail.", RED))
        return
    jail_role = discord.utils.get(ctx.guild.roles, name="Jailed")
    if not jail_role:
        jail_role = await ctx.guild.create_role(name="Jailed", color=discord.Color(0x36393f), reason="Jail system")
        for ch in ctx.guild.channels:
            try:
                await ch.set_permissions(jail_role, send_messages=False, speak=False, add_reactions=False, read_messages=False)
            except (discord.Forbidden, discord.HTTPException):
                pass
    jail_ch = discord.utils.get(ctx.guild.text_channels, name="jail")
    if not jail_ch:
        overwrites = {
            ctx.guild.default_role: discord.PermissionOverwrite(read_messages=False),
            jail_role: discord.PermissionOverwrite(read_messages=True, send_messages=False),
            ctx.guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }
        jail_ch = await ctx.guild.create_text_channel("jail", overwrites=overwrites)
    saved_roles = [r.id for r in member.roles if r != ctx.guild.default_role and not r.managed]
    jailed_members[member.id] = {"roles": saved_roles, "guild": ctx.guild.id}
    roles_to_remove = [r for r in member.roles if r != ctx.guild.default_role and not r.managed]
    if roles_to_remove:
        try:
            await member.remove_roles(*roles_to_remove, reason="Jail")
        except (discord.Forbidden, discord.HTTPException):
            pass
    try:
        await member.add_roles(jail_role, reason=reason)
    except (discord.Forbidden, discord.HTTPException):
        pass
    await ctx.send(embed=E(f"Jailed {member.mention} — {reason}"))
    await mod_log(ctx.guild, "Member Jailed", GRAY,
        User=f"{member} ({member.id})",
        Moderator=f"{ctx.author} ({ctx.author.id})",
        Reason=reason)

@Yoru.command(name="unjail")
@commands.has_permissions(manage_roles=True)
async def unjail(ctx, member: discord.Member = None):
    if member is None:
        await ctx.send(embed=E("Mention a user to unjail.", RED))
        return
    jail_role = discord.utils.get(ctx.guild.roles, name="Jailed")
    data = jailed_members.pop(member.id, None)
    try:
        if jail_role and jail_role in member.roles:
            await member.remove_roles(jail_role, reason="Unjail")
    except (discord.Forbidden, discord.HTTPException):
        pass
    if data:
        roles_to_add = []
        for role_id in data.get("roles", []):
            role = ctx.guild.get_role(role_id)
            if role and not role.managed:
                roles_to_add.append(role)
        if roles_to_add:
            try:
                await member.add_roles(*roles_to_add, reason="Unjail restore")
            except (discord.Forbidden, discord.HTTPException):
                pass
    await ctx.send(embed=E(f"Unjailed {member.mention}."))

@Yoru.command(name="role")
@commands.has_permissions(manage_roles=True)
async def give_role(ctx, member: discord.Member = None, *, role_name: str = None):
    if member is None or role_name is None:
        await ctx.send(embed=E("Usage: `;role <@user> <role name>`", RED))
        return
    role = discord.utils.get(ctx.guild.roles, name=role_name)
    if not role:
        await ctx.send(embed=E(f"Role `{role_name}` not found.", RED))
        return
    await member.add_roles(role)
    await ctx.send(embed=E(f"Gave {member.mention} the `{role.name}` role."))

@Yoru.command(name="removerole")
@commands.has_permissions(manage_roles=True)
async def remove_role(ctx, member: discord.Member = None, *, role_name: str = None):
    if member is None or role_name is None:
        await ctx.send(embed=E("Usage: `;removerole <@user> <role name>`", RED))
        return
    role = discord.utils.get(ctx.guild.roles, name=role_name)
    if not role:
        await ctx.send(embed=E(f"Role `{role_name}` not found.", RED))
        return
    await member.remove_roles(role)
    await ctx.send(embed=E(f"Removed `{role.name}` from {member.mention}."))

@Yoru.command(name="avatar", aliases=["av"])
async def av(ctx, member: discord.Member = None):
    member = member or ctx.author
    embed = discord.Embed(title=f"{member.display_name}'s Avatar", color=GRAY)
    embed.set_image(url=member.display_avatar.url)
    await ctx.send(embed=embed)

@Yoru.command(name="serverinfo", aliases=["si"])
async def serverinfo(ctx):
    guild = ctx.guild
    owner = guild.owner
    text_channels = len(guild.text_channels)
    voice_channels = len(guild.voice_channels)
    total_channels = text_channels + voice_channels
    total_members = guild.member_count
    humans = sum(1 for m in guild.members if not m.bot)
    bots = sum(1 for m in guild.members if m.bot)
    roles = len(guild.roles) - 1
    created_ts = int(guild.created_at.timestamp())

    embed = discord.Embed(title=guild.name, color=GRAY)
    embed.add_field(name="Owner", value=f"{owner.mention}\n`{owner}`", inline=True)
    embed.add_field(name="Prefix", value="`;`", inline=True)
    embed.add_field(name="Created", value=f"<t:{created_ts}:F>\n(<t:{created_ts}:R>)", inline=True)
    embed.add_field(
        name="Members",
        value=f"Total: **{total_members}**\nHumans: **{humans}**\nBots: **{bots}**",
        inline=True
    )
    embed.add_field(
        name="Channels",
        value=f"Text: **{text_channels}**\nVoice: **{voice_channels}**\nTotal: **{total_channels}**",
        inline=True
    )
    embed.add_field(name="Roles", value=f"**{roles}** roles", inline=True)
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    embed.set_footer(text=f"Server ID: {guild.id}")
    await ctx.send(embed=embed)

# ── FIXED JugoX: checks if bot's role is high enough before deleting ──
@Yoru.command(name="JugoX")
async def jugox(ctx, channel: discord.TextChannel = None):
    if ctx.author.id != ctx.guild.owner_id:
        await ctx.send(embed=E("Only the **server owner** can use this command.", RED))
        return
    target = channel or ctx.channel

    # Check if bot has permission to manage/delete this channel
    bot_member = ctx.guild.me
    if not bot_member.guild_permissions.manage_channels:
        await ctx.send(embed=E("I need **Manage Channels** permission to delete channels.", RED))
        return

    # Check channel position vs bot's top role — for category channels
    if hasattr(target, 'category') and target.category:
        cat = target.category
        # Check if bot can manage the category
        perms = cat.permissions_for(bot_member)
        if not perms.manage_channels:
            await ctx.send(embed=E("I don't have permission to manage that category's channels.", RED))
            return

    try:
        await target.delete(reason=f"JugoX — deleted by {ctx.author}")
    except discord.Forbidden:
        await ctx.send(embed=E("I don't have permission to delete that channel. Make sure my role is above any role that has channel overrides.", RED))
    except discord.HTTPException as e:
        await ctx.send(embed=E(f"Failed to delete channel: {e}", RED))

@Yoru.command(name="steal")
@commands.has_permissions(manage_emojis=True)
async def steal(ctx):
    if not ctx.message.reference:
        await ctx.send(embed=E("Reply to a message that has emojis to steal.", RED))
        return
    ref_msg = await ctx.channel.fetch_message(ctx.message.reference.message_id)
    custom_emojis = re.findall(r"<(a?):(\w+):(\d+)>", ref_msg.content)
    if not custom_emojis:
        await ctx.send(embed=E("No custom emojis found in that message.", RED))
        return
    stolen = []
    async with aiohttp.ClientSession() as session:
        for animated, name, emoji_id in custom_emojis:
            ext = "gif" if animated else "png"
            url = f"https://cdn.discordapp.com/emojis/{emoji_id}.{ext}"
            async with session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.read()
                    try:
                        new_emoji = await ctx.guild.create_custom_emoji(name=name, image=data)
                        stolen.append(str(new_emoji))
                    except discord.HTTPException:
                        pass
    if stolen:
        await ctx.send(embed=E(f"stolen: {''.join(stolen)}"))
    else:
        await ctx.send(embed=E("Failed to steal emojis.", RED))

@Yoru.command(name="backup")
@is_owner_or_admin()
async def backup(ctx):
    guild = ctx.guild
    data = {"name": guild.name, "roles": [], "categories": [], "channels": []}
    for role in guild.roles:
        if role.managed or role == guild.default_role:
            continue
        data["roles"].append({
            "name": role.name, "permissions": role.permissions.value,
            "color": role.color.value, "hoist": role.hoist,
            "mentionable": role.mentionable, "position": role.position,
        })
    for category in guild.categories:
        data["categories"].append({"name": category.name, "position": category.position})
    for ch in guild.text_channels:
        data["channels"].append({
            "type": "text", "name": ch.name, "topic": ch.topic or "",
            "position": ch.position, "category": ch.category.name if ch.category else None, "nsfw": ch.is_nsfw(),
        })
    for ch in guild.voice_channels:
        data["channels"].append({
            "type": "voice", "name": ch.name, "position": ch.position,
            "category": ch.category.name if ch.category else None, "user_limit": ch.user_limit,
        })
    backup_data[guild.id] = data
    embed = discord.Embed(title="Backup Created", description=f"Saved: {len(data['roles'])} roles, {len(data['categories'])} categories, {len(data['channels'])} channels.", color=GRAY)
    await ctx.send(embed=embed)

@Yoru.command(name="restore")
@is_owner_or_admin()
async def restore(ctx):
    data = backup_data.get(ctx.guild.id)
    if not data:
        await ctx.send(embed=E("No backup found. Run `;backup` first.", RED))
        return
    await ctx.send(embed=E("Restoring backup... this may take a moment."))
    existing_roles = {r.name: r for r in ctx.guild.roles}
    for r in sorted(data["roles"], key=lambda x: x["position"]):
        if r["name"] not in existing_roles:
            try:
                await ctx.guild.create_role(name=r["name"], permissions=discord.Permissions(r["permissions"]), color=discord.Color(r["color"]), hoist=r["hoist"], mentionable=r["mentionable"])
            except discord.HTTPException:
                pass
    existing_cats = {c.name: c for c in ctx.guild.categories}
    for cat in sorted(data["categories"], key=lambda x: x["position"]):
        if cat["name"] not in existing_cats:
            try:
                new_cat = await ctx.guild.create_category(cat["name"])
                existing_cats[cat["name"]] = new_cat
            except discord.HTTPException:
                pass
    existing_channels = {c.name for c in ctx.guild.channels}
    for ch in sorted(data["channels"], key=lambda x: x["position"]):
        if ch["name"] in existing_channels:
            continue
        cat = existing_cats.get(ch["category"]) if ch["category"] else None
        try:
            if ch["type"] == "text":
                await ctx.guild.create_text_channel(ch["name"], topic=ch["topic"], nsfw=ch["nsfw"], category=cat)
            elif ch["type"] == "voice":
                await ctx.guild.create_voice_channel(ch["name"], user_limit=ch["user_limit"], category=cat)
        except discord.HTTPException:
            pass
    await ctx.send(embed=E("Restore complete."))

async def fetch_tracks(query: str) -> list:
    """
    Returns a list of dicts: {title, webpage_url, url (direct stream or placeholder)}
    Supports: YouTube links, YouTube playlist links, search queries.
    """
    loop = asyncio.get_event_loop()
    is_url = query.startswith("http")

    def _extract():
        opts = {
            "format": "bestaudio/best",
            "quiet": True,
            "no_warnings": True,
            "source_address": "0.0.0.0",
            "ignoreerrors": True,
            "extract_flat": "in_playlist" if is_url else False,
            "noplaylist": False,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            search = query if is_url else f"ytsearch1:{query}"
            info = ydl.extract_info(search, download=False)
            if not info:
                return []
            results = []
            if "entries" in info:
                for entry in info["entries"]:
                    if not entry:
                        continue
                    results.append({
                        "title": entry.get("title", "Unknown"),
                        "webpage_url": entry.get("webpage_url") or entry.get("url", ""),
                        "url": entry.get("url", ""),
                    })
            else:
                results.append({
                    "title": info.get("title", "Unknown"),
                    "webpage_url": info.get("webpage_url", query),
                    "url": info.get("url", ""),
                })
            return results

    return await loop.run_in_executor(None, _extract)


async def resolve_stream_url(track: dict) -> str:
    """Resolve the final direct audio stream URL from a track dict."""
    # If it already looks like a direct stream, return it
    direct = track.get("url", "")
    if direct and direct.startswith("http") and ("googlevideo" in direct or "manifest" in direct):
        return direct

    # Otherwise re-extract the single track
    webpage = track.get("webpage_url", "") or direct
    if not webpage:
        return ""

    loop = asyncio.get_event_loop()

    def _resolve():
        opts = {
            "format": "bestaudio[ext=webm]/bestaudio/best",
            "quiet": True,
            "no_warnings": True,
            "source_address": "0.0.0.0",
            "ignoreerrors": True,
            "noplaylist": True,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(webpage, download=False)
            if info:
                return info.get("url", "")
        return ""

    return await loop.run_in_executor(None, _resolve)


async def play_next(guild_id: int, vc: discord.VoiceClient):
    queue = music_queues[guild_id]
    if not queue:
        music_now_playing.pop(guild_id, None)
        return

    track = queue.pop(0)
    music_now_playing[guild_id] = track

    stream_url = await resolve_stream_url(track)
    if not stream_url:
        asyncio.run_coroutine_threadsafe(play_next(guild_id, vc), Yoru.loop)
        return

    try:
        source = discord.FFmpegPCMAudio(stream_url, **FFMPEG_OPTIONS)
        source = discord.PCMVolumeTransformer(source, volume=music_volume[guild_id])
    except Exception:
        asyncio.run_coroutine_threadsafe(play_next(guild_id, vc), Yoru.loop)
        return

    def after_play(err):
        if err:
            print(f"[Music] Player error: {err}")
        if music_loop[guild_id]:
            music_queues[guild_id].insert(0, track)
        asyncio.run_coroutine_threadsafe(play_next(guild_id, vc), Yoru.loop)

    try:
        vc.play(source, after=after_play)
    except Exception as e:
        print(f"[Music] play() error: {e}")
        asyncio.run_coroutine_threadsafe(play_next(guild_id, vc), Yoru.loop)


@Yoru.command(name="play")
async def play(ctx, *, query: str = None):
    if query is None:
        await ctx.send(embed=E("Usage: `;play <song name / YouTube URL / playlist URL>`", RED))
        return
    if not ctx.author.voice:
        await ctx.send(embed=E("Join a voice channel first.", RED))
        return

    vc = ctx.voice_client
    if not vc:
        vc = await ctx.author.voice.channel.connect()
    elif vc.channel != ctx.author.voice.channel:
        await vc.move_to(ctx.author.voice.channel)

    msg = await ctx.send(embed=E("Searching..."))

    try:
        tracks = await fetch_tracks(query)
    except Exception as e:
        await msg.edit(embed=E(f"Error fetching tracks: `{e}`", RED))
        return

    if not tracks:
        await msg.edit(embed=E("No results found.", RED))
        return

    for t in tracks:
        music_queues[ctx.guild.id].append(t)

    was_playing = vc.is_playing() or vc.is_paused()

    if len(tracks) > 1:
        desc = f"Added **{len(tracks)} tracks** to queue."
    else:
        desc = f"Added to queue: **{tracks[0]['title']}**"

    if not was_playing:
        await play_next(ctx.guild.id, vc)
        np = music_now_playing.get(ctx.guild.id)
        if np:
            desc = f"Now playing: **{np['title']}**"

    await msg.edit(embed=E(desc))


@Yoru.command(name="playnow")
async def playnow(ctx, *, query: str = None):
    if query is None:
        await ctx.send(embed=E("Usage: `;playnow <song name or URL>`", RED))
        return
    if not ctx.author.voice:
        await ctx.send(embed=E("Join a voice channel first.", RED))
        return

    vc = ctx.voice_client
    if not vc:
        vc = await ctx.author.voice.channel.connect()
    elif vc.channel != ctx.author.voice.channel:
        await vc.move_to(ctx.author.voice.channel)

    msg = await ctx.send(embed=E("Searching..."))

    try:
        tracks = await fetch_tracks(query)
    except Exception as e:
        await msg.edit(embed=E(f"Error fetching tracks: `{e}`", RED))
        return

    if not tracks:
        await msg.edit(embed=E("No results found.", RED))
        return

    for i, t in enumerate(tracks):
        music_queues[ctx.guild.id].insert(i, t)

    if vc.is_playing() or vc.is_paused():
        vc.stop()
    else:
        await play_next(ctx.guild.id, vc)

    np = music_now_playing.get(ctx.guild.id)
    title = np["title"] if np else tracks[0]["title"]
    await msg.edit(embed=E(f"Now playing: **{title}**"))


@Yoru.command(name="skip")
async def skip(ctx):
    vc = ctx.voice_client
    if not vc or (not vc.is_playing() and not vc.is_paused()):
        await ctx.send(embed=E("Nothing is playing.", RED))
        return
    vc.stop()
    await ctx.send(embed=E("Skipped."))


@Yoru.command(name="pause")
async def pause(ctx):
    vc = ctx.voice_client
    if vc and vc.is_playing():
        vc.pause()
        await ctx.send(embed=E("Paused."))
    else:
        await ctx.send(embed=E("Nothing is playing.", RED))


@Yoru.command(name="resume")
async def resume(ctx):
    vc = ctx.voice_client
    if vc and vc.is_paused():
        vc.resume()
        await ctx.send(embed=E("Resumed."))
    else:
        await ctx.send(embed=E("Nothing is paused.", RED))


@Yoru.command(name="stop")
async def stop(ctx):
    vc = ctx.voice_client
    if vc:
        music_queues[ctx.guild.id].clear()
        music_now_playing.pop(ctx.guild.id, None)
        if vc.is_playing() or vc.is_paused():
            vc.stop()
        await vc.disconnect()
    await ctx.send(embed=E("Stopped and cleared queue."))


@Yoru.command(name="shuffle")
async def shuffle(ctx):
    queue = music_queues[ctx.guild.id]
    if not queue:
        await ctx.send(embed=E("Queue is empty.", RED))
        return
    random.shuffle(queue)
    await ctx.send(embed=E("Queue shuffled."))


@Yoru.command(name="volume")
async def volume(ctx, vol: int = None):
    if vol is None or not (0 <= vol <= 100):
        await ctx.send(embed=E("Usage: `;volume <0-100>`", RED))
        return
    music_volume[ctx.guild.id] = vol / 100
    vc = ctx.voice_client
    if vc and vc.source:
        vc.source.volume = vol / 100
    await ctx.send(embed=E(f"Volume set to **{vol}%**."))


@Yoru.command(name="queue")
async def queue_cmd(ctx):
    q = music_queues[ctx.guild.id]
    np = music_now_playing.get(ctx.guild.id)
    np_title = np["title"] if np else "Nothing"

    if not q:
        desc = f"▶️ Now playing: **{np_title}**\n\nQueue is empty."
    else:
        tracks = "\n".join(f"`{i+1}.` {t['title']}" for i, t in enumerate(q[:10]))
        more = f"\n*...and {len(q)-10} more*" if len(q) > 10 else ""
        desc = f"▶️ Now playing: **{np_title}**\n\n{tracks}{more}"

    embed = discord.Embed(title="Queue", description=desc, color=GRAY)
    await ctx.send(embed=embed)


@Yoru.command(name="np")
async def now_playing(ctx):
    np = music_now_playing.get(ctx.guild.id)
    if not np:
        await ctx.send(embed=E("Nothing is playing.", RED))
    else:
        title = np.get("title", "Unknown") if isinstance(np, dict) else str(np)
        webpage = np.get("webpage_url", "") if isinstance(np, dict) else ""
        desc = f"▶️ Now playing: **[{title}]({webpage})**" if webpage else f"▶️ Now playing: **{title}**"
        await ctx.send(embed=E(desc))


@Yoru.command(name="loop")
async def loop_cmd(ctx):
    music_loop[ctx.guild.id] = not music_loop[ctx.guild.id]
    state = "enabled" if music_loop[ctx.guild.id] else "disabled"
    await ctx.send(embed=E(f"Loop **{state}**."))


@Yoru.command(name="debug")
async def debug_cmd(ctx):
    vc = ctx.voice_client
    if not vc:
        await ctx.send(embed=E("Not in a voice channel.", RED))
    else:
        embed = discord.Embed(title="Debug", color=GRAY, description=(
            f"Connected: {vc.is_connected()}\n"
            f"Playing: {vc.is_playing()}\n"
            f"Paused: {vc.is_paused()}\n"
            f"Queue length: {len(music_queues[ctx.guild.id])}\n"
            f"Volume: {int(music_volume[ctx.guild.id]*100)}%\n"
            f"Loop: {music_loop[ctx.guild.id]}"
        ))
        await ctx.send(embed=embed)

HELP_PAGES = [
    {
        "title": "Antinuke & Protection",
        "commands": [
            (";setup", None, "Enable all modules + log channel + J2C lobby + ctrl panel"),
            (";antinuke enable", None, "Enable global antinuke protection"),
            (";antinuke disable", None, "Disable global antinuke protection"),
            (";antinuke status", None, "View status of all modules"),
            (";cmdx <module> <on/off>", None, "Toggle a specific antinuke module"),
        ],
    },
    {
        "title": "Whitelist",
        "commands": [
            (";whitelist add <@user>", None, "Add a user to the antinuke whitelist"),
            (";whitelist remove <@user>", None, "Remove a user from the whitelist"),
            (";whitelist show", None, "List all whitelisted users"),
            (";multiwhitelist add/remove ...", None, "Bulk add or remove whitelisted users"),
        ],
    },
    {
        "title": "Moderation",
        "commands": [
            (";ban <@user> [reason]", None, "Ban a member from the server"),
            (";unban <user_id>", None, "Unban a user by ID"),
            (";kick <@user> [reason]", None, "Kick a member from the server"),
            (";jail <@user> [reason]", None, "Jail a member — removes all roles"),
            (";unjail <@user>", None, "Release a member from jail and restore roles"),
            (";role <@user> <role>", None, "Give a role to a member"),
            (";removerole <@user> <role>", None, "Remove a role from a member"),
            (";JugoX [#channel]", None, "Delete a channel (server owner only)"),
        ],
    },
    {
        "title": "Utility",
        "commands": [
            (";serverinfo", ";si", "View server info — owner, members, channels, roles"),
            (";avatar [@user]", ";av", "View a user's avatar"),
            (";steal", None, "Reply to a message to steal its emojis"),
            (";backup", None, "Back up server roles and channels"),
            (";restore", None, "Restore server from backup"),
        ],
    },
    {
        "title": "Music",
        "commands": [
            (";play <song/URL/playlist>", None, "Play a song, URL, or YouTube playlist"),
            (";playnow <song>", None, "Immediately play a song, interrupting current"),
            (";skip", None, "Skip the current track"),
            (";pause", None, "Pause playback"),
            (";resume", None, "Resume playback"),
            (";stop", None, "Stop and clear the queue"),
            (";shuffle", None, "Shuffle the queue"),
            (";loop", None, "Toggle loop mode"),
            (";volume <0-100>", None, "Set playback volume"),
            (";queue", None, "Show the current queue"),
            (";np", None, "Show the currently playing track"),
            (";debug", None, "Debug voice and player state"),
        ],
    },
]

class HelpView(discord.ui.View):
    def __init__(self, author_id):
        super().__init__(timeout=60)
        self.page = 0
        self.author_id = author_id
        self._update_buttons()

    def _update_buttons(self):
        self.prev_btn.disabled = self.page == 0
        self.next_btn.disabled = self.page == len(HELP_PAGES) - 1
        for i, btn in enumerate(self.page_btns):
            btn.style = discord.ButtonStyle.primary if i == self.page else discord.ButtonStyle.secondary

    def build_embed(self):
        data = HELP_PAGES[self.page]
        embed = discord.Embed(title=data["title"], color=GRAY)
        embed.set_footer(text=f"Page {self.page + 1}/{len(HELP_PAGES)}  •  Prefix: ;")
        lines = []
        for cmd, alias, desc in data["commands"]:
            alias_text = f" ({alias})" if alias else ""
            lines.append(f"> `{cmd}`{alias_text} — {desc}")
        embed.description = "\n".join(lines)
        return embed

    async def _check(self, interaction):
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("This isn't your help menu.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="<", style=discord.ButtonStyle.secondary, custom_id="prev")
    async def prev_btn(self, interaction, button):
        if not await self._check(interaction):
            return
        self.page = max(0, self.page - 1)
        self._update_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Antinuke", style=discord.ButtonStyle.secondary, custom_id="p0")
    async def page0_btn(self, interaction, button):
        if not await self._check(interaction):
            return
        self.page = 0
        self._update_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Whitelist", style=discord.ButtonStyle.secondary, custom_id="p1")
    async def page1_btn(self, interaction, button):
        if not await self._check(interaction):
            return
        self.page = 1
        self._update_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Mod", style=discord.ButtonStyle.secondary, custom_id="p2")
    async def page2_btn(self, interaction, button):
        if not await self._check(interaction):
            return
        self.page = 2
        self._update_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Utility", style=discord.ButtonStyle.secondary, custom_id="p3")
    async def page3_btn(self, interaction, button):
        if not await self._check(interaction):
            return
        self.page = 3
        self._update_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Music", style=discord.ButtonStyle.secondary, custom_id="p4")
    async def page4_btn(self, interaction, button):
        if not await self._check(interaction):
            return
        self.page = 4
        self._update_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label=">", style=discord.ButtonStyle.secondary, custom_id="next")
    async def next_btn(self, interaction, button):
        if not await self._check(interaction):
            return
        self.page = min(len(HELP_PAGES) - 1, self.page + 1)
        self._update_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @property
    def page_btns(self):
        return [self.page0_btn, self.page1_btn, self.page2_btn, self.page3_btn, self.page4_btn]

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True

Yoru.remove_command("help")

@Yoru.command(name="help")
async def help_cmd(ctx):
    view = HelpView(author_id=ctx.author.id)
    await ctx.send(embed=view.build_embed(), view=view)

@Yoru.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send(embed=E("You don't have permission to use this command.", RED))
    elif isinstance(error, commands.MemberNotFound):
        await ctx.send(embed=E("Member not found.", RED))
    elif isinstance(error, commands.UserNotFound):
        await ctx.send(embed=E("User not found.", RED))
    elif isinstance(error, commands.BadArgument):
        await ctx.send(embed=E(f"Bad argument: {error}", RED))
    elif isinstance(error, commands.CheckFailure):
        pass
    else:
        print(f"[{get_time()}] Unhandled error: {error}")

@Yoru.event
async def on_guild_channel_create(channel):
    if not antinuke_settings["enabled"] or not antinuke_settings["channel_create"]:
        return
    entry = await get_audit_entry(channel.guild, discord.AuditLogAction.channel_create)
    if entry is None or is_protected(entry.user.id):
        return
    await safe_ban(channel.guild, entry.user)
    await antinuke_log(channel.guild, "Channel Create", Yoru.user, entry.user)
    try:
        await channel.delete()
    except discord.HTTPException:
        pass

@Yoru.event
async def on_guild_channel_delete(channel):
    if not antinuke_settings["enabled"] or not antinuke_settings["channel_delete"]:
        return
    entry = await get_audit_entry(channel.guild, discord.AuditLogAction.channel_delete)
    if entry is None or is_protected(entry.user.id):
        return
    await safe_ban(channel.guild, entry.user)
    await antinuke_log(channel.guild, "Channel Delete", Yoru.user, entry.user)
    try:
        new_channel = await channel.clone(reason="Antinuke restore")
        await new_channel.edit(position=channel.position)
    except discord.HTTPException:
        pass

@Yoru.event
async def on_guild_channel_update(before, after):
    if not antinuke_settings["enabled"] or not antinuke_settings["rename_channel"]:
        return
    if before.name == after.name:
        return
    entry = await get_audit_entry(after.guild, discord.AuditLogAction.channel_update)
    if entry is None or is_protected(entry.user.id):
        return
    try:
        await after.edit(name=before.name, reason="Antinuke restore")
    except discord.HTTPException:
        pass
    await safe_ban(after.guild, entry.user)
    await antinuke_log(after.guild, "Rename Channel", Yoru.user, entry.user)

@Yoru.event
async def on_guild_role_create(role):
    if not antinuke_settings["enabled"] or not antinuke_settings["role_create"]:
        return
    entry = await get_audit_entry(role.guild, discord.AuditLogAction.role_create)
    if entry is None or is_protected(entry.user.id):
        return
    await safe_ban(role.guild, entry.user)
    await antinuke_log(role.guild, "Role Create", Yoru.user, entry.user)
    try:
        await role.delete(reason="Antinuke")
    except discord.HTTPException:
        pass

@Yoru.event
async def on_guild_role_delete(role):
    if not antinuke_settings["enabled"] or not antinuke_settings["role_delete"]:
        return
    entry = await get_audit_entry(role.guild, discord.AuditLogAction.role_delete)
    if entry is None or is_protected(entry.user.id):
        return
    await safe_ban(role.guild, entry.user)
    await antinuke_log(role.guild, "Role Delete", Yoru.user, entry.user)
    try:
        await role.guild.create_role(
            name=role.name, permissions=role.permissions, color=role.color,
            hoist=role.hoist, mentionable=role.mentionable, reason="Antinuke restore",
        )
    except discord.HTTPException:
        pass

@Yoru.event
async def on_webhooks_update(channel):
    if not antinuke_settings["enabled"] or not antinuke_settings["create_webhook"]:
        return
    entry = await get_audit_entry(channel.guild, discord.AuditLogAction.webhook_create)
    if entry is None or is_protected(entry.user.id):
        return
    await safe_ban(channel.guild, entry.user)
    await antinuke_log(channel.guild, "Create Webhook", Yoru.user, entry.user)
    try:
        webhooks = await channel.webhooks()
        for webhook in webhooks:
            if entry.target and webhook.id == entry.target.id:
                await webhook.delete(reason="Antinuke")
    except discord.HTTPException:
        pass

@Yoru.event
async def on_member_join(member):
    if not antinuke_settings["enabled"] or not antinuke_settings["integration_bot"]:
        return
    if not member.bot:
        return
    entry = await get_audit_entry(member.guild, discord.AuditLogAction.bot_add)
    if entry is None or is_protected(entry.user.id):
        return
    await safe_ban(member.guild, member)
    await safe_ban(member.guild, entry.user)
    await antinuke_log(member.guild, "Integration Bot", Yoru.user, entry.user)

@Yoru.event
async def on_member_ban(guild, user):
    if not antinuke_settings["enabled"] or not antinuke_settings["ban"]:
        return
    entry = await get_audit_entry(guild, discord.AuditLogAction.ban)
    if entry is None or is_protected(entry.user.id):
        return
    await safe_ban(guild, entry.user)
    await safe_unban(guild, user)
    await antinuke_log(guild, "Ban", Yoru.user, entry.user)

@Yoru.event
async def on_guild_update(before, after):
    if not antinuke_settings["enabled"] or not antinuke_settings["guild"]:
        return
    entry = await get_audit_entry(after, discord.AuditLogAction.guild_update)
    if entry is None or is_protected(entry.user.id):
        return
    try:
        await after.edit(
            name=before.name,
            icon=await before.icon.read() if before.icon else None,
            reason="Antinuke restore",
        )
    except discord.HTTPException:
        pass
    await safe_ban(after, entry.user)
    await antinuke_log(after, "Guild Update", Yoru.user, entry.user)

@Yoru.event
async def on_voice_state_update(member, before, after):
    guild = member.guild
    lobby_id = j2c_lobby.get(guild.id)

    if after.channel and after.channel.id == lobby_id:
        category = after.channel.category
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(connect=False),
            member: discord.PermissionOverwrite(
                connect=True, manage_channels=True,
                move_members=True, mute_members=True
            ),
            guild.me: discord.PermissionOverwrite(connect=True, manage_channels=True),
        }
        vc = await guild.create_voice_channel(
            name=f"{member.display_name}'s Channel",
            category=category,
            overwrites=overwrites,
        )
        temp_voice_channels[vc.id] = member.id
        try:
            await member.move_to(vc)
        except discord.HTTPException:
            pass

    if before.channel and before.channel.id in temp_voice_channels:
        vc = guild.get_channel(before.channel.id)
        if vc and len(vc.members) == 0:
            try:
                await vc.delete(reason="Temp voice channel empty")
            except discord.HTTPException:
                pass
            temp_voice_channels.pop(before.channel.id, None)
            vc_blacklists.pop(before.channel.id, None)

    if after.channel and after.channel.id in temp_voice_channels:
        if member.id in vc_blacklists.get(after.channel.id, set()):
            try:
                await member.move_to(None)
            except discord.HTTPException:
                pass

@Yoru.event
async def on_message(message):
    if message.author.bot:
        await Yoru.process_commands(message)
        return

    if message.guild and message.content.strip() == f"<@{Yoru.user.id}>":
        await message.channel.send(embed=E(f"{message.author.mention}: Guild prefix: `;`"))
        return

    if antinuke_settings["enabled"] and message.author.id not in whitelisted_users:
        if antinuke_settings["everyone_here"] and (
            "@everyone" in message.content or "@here" in message.content
        ):
            try:
                await message.delete()
                await safe_ban(message.guild, message.author)
            except discord.HTTPException:
                pass
            return
        if antinuke_settings["purgelink"]:
            link_pattern = re.compile(r"https?://[^\s]+")
            if link_pattern.search(message.content):
                try:
                    await message.delete()
                except discord.HTTPException:
                    pass
                return

    await Yoru.process_commands(message)

@Yoru.event
async def on_ready():
    print(Colorate.Horizontal(
        Colors.green_to_blue,
        f" [{get_time()}] Logged in as {Yoru.user} (ID: {Yoru.user.id})"
    ))
    Yoru.add_view(VCControlView())
    await Yoru.change_presence(
        status=discord.Status.online,
        activity=discord.Streaming(name=";help", url="https://www.twitch.tv/placeholder")
    )

keep_alive()
Yoru.run(token)