# ... existing code ...

@bot.command()
async def remove(ctx: commands.Context):
    role_name = "1"  # change to the exact role name you want to remove

    role = discord.utils.get(ctx.guild.roles, name=role_name)
    if role is None:
        await ctx.send(f"Role `{role_name}` doesn't exist.")
        return

    try:
        await ctx.author.remove_roles(role)
        await ctx.send(f"{ctx.author.mention} has had the {role.mention} role removed.")
    except discord.Forbidden:
        await ctx.send("I don't have permission to manage roles.")
    except discord.HTTPException:
        await ctx.send("Something went wrong while removing the role.")

# ... existing code ...
