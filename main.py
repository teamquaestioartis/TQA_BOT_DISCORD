import os
import logging

import discord
from discord.ext import commands
from dotenv import load_dotenv
from discord import app_commands

# Load environment variables
load_dotenv()
token = os.getenv("DISCORD_TOKEN")
print("Token is:", "SET" if token else "NOT SET")

if not token:
    raise RuntimeError("DISCORD_TOKEN not set in environment (.env file)")

# Logging for discord.py
handler = logging.FileHandler(filename="discord.log", encoding="utf-8", mode="w")

# Intents
intents = discord.Intents.default()
intents.members = True            # to receive member events
intents.message_content = True    # needed for prefix commands like /hello

# Bot setup
bot = commands.Bot(command_prefix="/", intents=intents)

TEST_GUILD_ID = 123456789012345678  # replace with your server's ID


def has_manage_roles_or_admin(member: discord.Member) -> bool:
    """
    Returns True if the member has Administrator permissions OR
    has the 'Manage Roles' permission (from any of their roles).
    """
    perms = member.guild_permissions
    return perms.administrator or perms.manage_roles


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    print("------")

    guild = discord.Object(id=TEST_GUILD_ID)
    try:
        await bot.tree.sync(guild=guild)
        print("Slash commands synced to test guild.")
    except Exception as e:
        print(f"Failed to sync commands: {e}")


@bot.event
async def on_member_join(member: discord.Member):
    """Send a welcome message to the system channel (if set) when a member joins."""
    channel = member.guild.system_channel
    if channel is not None:
        await channel.send(f"Welcome to the server, {member.mention}!")


@bot.event
async def on_message(message: discord.Message):
    """Process commands while ignoring the bot's own messages."""
    if message.author.bot:
        return

    await bot.process_commands(message)


@bot.event
async def on_command_error(ctx: commands.Context, error: commands.CommandError):
    if isinstance(error, commands.CommandNotFound):
        await ctx.send("Command not found!")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send("Please specify a command!")
    elif isinstance(error, commands.BadArgument):
        await ctx.send("Bad argument!")
    else:
        logging.exception("Unexpected error in command", exc_info=error)
        await ctx.send("An unexpected error occurred.")


@bot.command()
async def hello(ctx: commands.Context):
    await ctx.send(f"hello {ctx.author.mention}!")


@bot.command()
async def assign(
    ctx: commands.Context,
    member: discord.Member | None = None,
    *,
    roles_arg: str = "",
):
    """
    Assign one or more roles to a member (or yourself if no member is given).

    Usage examples:
      /assign @User @Role1 @Role2
      /assign @User Role1, Role Two, Another Role
      /assign Role1, Role Two       (assign to yourself)
    """
    # Who is invoking the command
    invoker = ctx.author
    if not isinstance(invoker, discord.Member):
        invoker = ctx.guild.get_member(ctx.author.id)

    if invoker is None or not has_manage_roles_or_admin(invoker):
        await ctx.send(
            "You must have the 'Manage Roles' permission or Administrator permissions to use this command."
        )
        return

    # Target of the role change
    target: discord.Member | None = member
    if target is None:
        if isinstance(ctx.author, discord.Member):
            target = ctx.author
        else:
            target = ctx.guild.get_member(ctx.author.id)

    if target is None:
        await ctx.send("Could not determine which member to assign roles to.")
        return

    roles_to_add: list[discord.Role] = []
    missing_names: list[str] = []

    # If roles are mentioned directly in the message
    if ctx.message.role_mentions:
        roles_to_add = list(ctx.message.role_mentions)
    else:
        if not roles_arg:
            await ctx.send("Please specify at least one role (by mention or exact name).")
            return

        # Split input into comma-separated role names
        raw_requested = [name.strip() for name in roles_arg.split(",") if name.strip()]
        if not raw_requested:
            await ctx.send("Please specify at least one valid role name.")
            return

        # Auto-detect roles from the server's roles list
        for name in raw_requested:
            role = discord.utils.get(ctx.guild.roles, name=name)
            if role is None:
                missing_names.append(name)
            else:
                roles_to_add.append(role)

    if not roles_to_add:
        if missing_names:
            await ctx.send(
                "I couldn't find these roles: "
                + ", ".join(f"`{n}`" for n in missing_names)
            )
        else:
            await ctx.send("No valid roles to assign were provided.")
        return

    try:
        await target.add_roles(*roles_to_add)
    except discord.Forbidden:
        await ctx.send("I don't have permission to manage roles.")
        return
    except discord.HTTPException:
        await ctx.send("Something went wrong while assigning the roles.")
        return

    added_mentions = ", ".join(role.mention for role in roles_to_add)
    message = f"{target.mention} has been given the following roles: {added_mentions}"

    if missing_names:
        message += "\nHowever, I couldn't find: " + ", ".join(f"`{n}`" for n in missing_names)

    await ctx.send(message)


@bot.command()
async def fire(
    ctx: commands.Context,
    member: discord.Member | None = None,
    *,
    role_name: str,
):
    """
    Fire (remove) a role from a member (or yourself by default), or fire all roles.

    Usage examples:
      /fire @User Role1
      /fire @User @SomeRole
      /fire @User all          -> remove all roles from @User (except @everyone)

      /fire all                -> remove all roles from yourself
    """
    invoker = ctx.author
    if not isinstance(invoker, discord.Member):
        invoker = ctx.guild.get_member(ctx.author.id)

    if invoker is None or not has_manage_roles_or_admin(invoker):
        await ctx.send(
            "You must have the 'Manage Roles' permission or Administrator permissions to use this command."
        )
        return

    # Target of the removal
    target: discord.Member | None = member
    if target is None:
        if isinstance(ctx.author, discord.Member):
            target = ctx.author
        else:
            target = ctx.guild.get_member(ctx.author.id)

    if target is None:
        await ctx.send("Could not determine which member to fire roles from.")
        return

    # "/fire ... all": remove all non-default roles from target
    if role_name.lower() == "all":
        roles_to_remove = [r for r in target.roles if not r.is_default()]

        if not roles_to_remove:
            if target == invoker:
                await ctx.send("You don't have any removable roles.")
            else:
                await ctx.send(f"{target.mention} doesn't have any removable roles.")
            return

        try:
            await target.remove_roles(*roles_to_remove)
            removed_mentions = ", ".join(r.mention for r in roles_to_remove)
            await ctx.send(
                f"{target.mention} has been fired from all roles: {removed_mentions}"
            )
        except discord.Forbidden:
            await ctx.send("I don't have permission to manage roles.")
        except discord.HTTPException:
            await ctx.send("Something went wrong while removing roles.")
        return

    # Normal single-role removal:
    # Prefer mentioned role if present
    if ctx.message.role_mentions:
        role = ctx.message.role_mentions[0]
    else:
        # Look up by exact name from the server's roles
        role = discord.utils.get(ctx.guild.roles, name=role_name)

    if role is None:
        await ctx.send(f"Role `{role_name}` doesn't exist or wasn't found.")
    elif role not in target.roles:
        await ctx.send(f"{target.mention} doesn't have the {role.mention} role.")
    else:
        try:
            await target.remove_roles(role)
            await ctx.send(f"{target.mention} has been fired from {role.mention}.")
        except discord.Forbidden:
            await ctx.send("I don't have permission to manage roles.")
        except discord.HTTPException:
            await ctx.send("Something went wrong while removing the role.")


@bot.tree.command(
    name="fire",
    description="Fire (remove) a role from a member (or yourself) by name, or fire all roles"
)
@app_commands.describe(
    role_name="Exact role name to remove, or 'all' to remove all roles from the target",
    target="The member whose role(s) should be removed (default: yourself)",
)
async def fire_slash(
    interaction: discord.Interaction,
    role_name: str,
    target: discord.Member | None = None,
):
    guild = interaction.guild
    if guild is None:
        await interaction.response.send_message(
            "This command can only be used in a server.",
            ephemeral=True
        )
        return

    invoker = interaction.user
    if not isinstance(invoker, discord.Member):
        invoker = guild.get_member(interaction.user.id)

    if invoker is None:
        await interaction.response.send_message(
            "Could not find you as a member of this server.",
            ephemeral=True
        )
        return

    # Permission check: must have Manage Roles or Administrator
    if not has_manage_roles_or_admin(invoker):
        await interaction.response.send_message(
            "You must have the 'Manage Roles' permission or Administrator permissions to use this command.",
            ephemeral=True
        )
        return

    target_member: discord.Member | None = target
    if target_member is None:
        target_member = invoker

    # Handle "all" for slash command
    if role_name.lower() == "all":
        roles_to_remove = [r for r in target_member.roles if not r.is_default()]

        if not roles_to_remove:
            if target_member == invoker:
                msg = "You don't have any removable roles."
            else:
                msg = f"{target_member.mention} doesn't have any removable roles."
            await interaction.response.send_message(msg, ephemeral=True)
            return

        try:
            await target_member.remove_roles(*roles_to_remove)
        except discord.Forbidden:
            await interaction.response.send_message(
                "I don't have permission to manage roles.",
                ephemeral=True
            )
            return
        except discord.HTTPException:
            await interaction.response.send_message(
                "Something went wrong while removing roles.",
                ephemeral=True
            )
            return

        removed_mentions = ", ".join(r.mention for r in roles_to_remove)
        await interaction.response.send_message(
            f"{target_member.mention} has been fired from all roles: {removed_mentions}",
            ephemeral=True
        )
        return

    # Normal single-role removal: auto-detect from guild roles
    role = discord.utils.get(guild.roles, name=role_name)

    if role is None:
        await interaction.response.send_message(
            f"Role `{role_name}` not found.",
            ephemeral=True
        )
        return

    if role not in target_member.roles:
        await interaction.response.send_message(
            f"{target_member.mention} doesn't have the {role.mention} role.",
            ephemeral=True
        )
        return

    try:
        await target_member.remove_roles(role)
        await interaction.response.send_message(
            f"{target_member.mention} has been fired from {role.mention}.",
            ephemeral=True
        )
    except discord.Forbidden:
        await interaction.response.send_message(
            "I don't have permission to manage roles.",
            ephemeral=True
        )
    except discord.HTTPException:
        await interaction.response.send_message(
            "Something went wrong while removing the role.",
            ephemeral=True
        )


@bot.tree.command(
    name="assign",
    description="Give a member (or yourself) one or more roles by name"
)
@app_commands.describe(
    roles="Comma-separated list of exact role names (e.g. Role1, Role Two)",
    target="The member to assign roles to (default: yourself)",
)
async def assign_slash(
    interaction: discord.Interaction,
    roles: str,
    target: discord.Member | None = None,
):
    guild = interaction.guild
    if guild is None:
        await interaction.response.send_message(
            "This command can only be used in a server.",
            ephemeral=True
        )
        return

    invoker = interaction.user
    if not isinstance(invoker, discord.Member):
        invoker = guild.get_member(interaction.user.id)

    if invoker is None:
        await interaction.response.send_message(
            "Could not find you as a member of this server.",
            ephemeral=True
        )
        return

    # Permission check: must have Manage Roles or Administrator
    if not has_manage_roles_or_admin(invoker):
        await interaction.response.send_message(
            "You must have the 'Manage Roles' permission or Administrator permissions to use this command.",
            ephemeral=True
        )
        return

    target_member: discord.Member | None = target
    if target_member is None:
        target_member = invoker

    raw_requested = [name.strip() for name in roles.split(",") if name.strip()]
    if not raw_requested:
        await interaction.response.send_message(
            "Please provide at least one valid role name (comma-separated).",
            ephemeral=True
        )
        return

    roles_to_add: list[discord.Role] = []
    missing_names: list[str] = []

    # Auto-detect roles from guild roles list
    for name in raw_requested:
        role = discord.utils.get(guild.roles, name=name)
        if role is None:
            missing_names.append(name)
        else:
            roles_to_add.append(role)

    if not roles_to_add:
        await interaction.response.send_message(
            "I couldn't find any of the specified roles: "
            + ", ".join(f"`{n}`" for n in missing_names),
            ephemeral=True
        )
        return

    try:
        await target_member.add_roles(*roles_to_add)
    except discord.Forbidden:
        await interaction.response.send_message(
            "I don't have permission to manage roles.",
            ephemeral=True
        )
        return
    except discord.HTTPException:
        await interaction.response.send_message(
            "Something went wrong while assigning the roles.",
            ephemeral=True
        )
        return

    added_mentions = ", ".join(role.mention for role in roles_to_add)
    message = f"{target_member.mention} has been given the following roles: {added_mentions}"

    if missing_names:
        message += "\nHowever, I couldn't find: " + ", ".join(f"`{n}`" for n in missing_names)

    await interaction.response.send_message(message, ephemeral=True)

bot.run(token, log_handler=handler, log_level=logging.DEBUG)
