import discord
from discord.ext import commands
import bot_package.Custom_func as Cf
import bot_package.data as data
from discord import app_commands
import time

async def item_autocomplete(interaction : discord.Interaction, current : str) -> list[app_commands.Choice[str]] :
    usable_item=["Token secret"]
    bag = await Cf.get_bag(interaction.user.id)
    item_list=[]
    for item in usable_item:
        if item in bag and item.casefold().startswith(current.casefold()):
            item_list.append(app_commands.Choice(name=item, value=item))
    return item_list[:25] # Limit to 25 choices for discord limitation


class Equip(commands.Cog):
    """
    Module pour équiper vos trésors.
    """

    @commands.hybrid_command(name="equip")
    async def equip(self, ctx: commands.Context, treasure: str):
        """
        Equipe un trésor de votre sac, seulement un trésor peut-être equipé à la fois.
        """
        user_id = ctx.author.id
        bag = await Cf.get_bag(user_id)  # Get the user's bag

        # Check if the treasure is in the bag and is a valid treasure
        if treasure not in bag or bag[treasure][0] != "treasure":
            embed = discord.Embed(
                title="❌ Impossible d'équiper ce trésor",
                description="Ce trésor n'est pas dans votre sac ou n'est pas un trésor valide.",
                color=discord.Color.red()
            )
            return await ctx.send(embed=embed)

        embed = discord.Embed(
                title="✅ Trésor équipé !",
                description=f"Vous avez équipé le trésor **{treasure}**.",
                color=discord.Color.green()
            )
        if not bag.get("equipped_treasure") == None:
            embed.add_field(name="Vous aviez déjà un trésor équipé, celui ci a été remplacé.", value=f"> Ancien trésor: {bag.get("equipped_treasure")}")
            

        # Equip the treasure (only one at a time)
        bag["equipped_treasure"] = treasure
        await Cf.save_bag(bag, user_id)  # Save the updated bag

        
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="equipped")
    async def equipped(self, ctx: commands.Context):
        """
        New ✨! Affiche le trésor actuellement équipé.
        """
        user_id = ctx.author.id
        bag = await Cf.get_bag(user_id)  # Get the user's bag
        treasure = bag.get("equipped_treasure")  # Get the equipped treasure

        if not treasure:
            embed = discord.Embed(
                title="Aucun trésor équipé",
                description="Vous n'avez actuellement aucun trésor équipé. Faites `/equip <trésor>` pour en équiper un.",
                color=discord.Color.orange()
            )
        else:
            embed = discord.Embed(
                title="Trésor équipé",
                description=f"Vous avez actuellement équipé : **{treasure}**.",
                color=discord.Color.blue()
            )
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="unequip")
    async def unequip(self, ctx: commands.Context):
        """
        Déséquipe le trésor actuellement équipé.
        """
        user_id = ctx.author.id
        bag = await Cf.get_bag(user_id)  # Get the user's bag
        treasure = bag.get("equipped_treasure")  # Get the equipped treasure

        if not treasure:
            embed = discord.Embed(
                title="Aucun trésor à déséquiper",
                description="Vous n'avez aucun trésor équipé.",
                color=discord.Color.orange()
            )
            return await ctx.send(embed=embed)

        # Unequip the treasure
        bag["equipped_treasure"] = None
        await Cf.save_bag(bag, user_id)  # Save the updated bag

        embed = discord.Embed(
            title="Trésor déséquipé",
            description=f"Le trésor **{treasure}** a été déséquipé.",
            color=discord.Color.green()
        )
        await ctx.send(embed=embed)



    
    @commands.hybrid_command(name="use_item")
    @app_commands.autocomplete(item=item_autocomplete)
    async def use_item(self, ctx: commands.Context, item: str):
        if item.strip().casefold() != "token secret":
            fail_embed = discord.Embed(
                title="Objet invalide",
                description="Cet objet n'a pas encore de fonction.",
                color=discord.Color.red()
            )
            return await ctx.send(embed=fail_embed)

        item = "Token secret"
        user_id = ctx.author.id
        bag = await Cf.get_bag(user_id)
        token_item = bag.get(item)
        if not isinstance(token_item, list) or not token_item or token_item[0] != "obj":
            fail_embed = discord.Embed(
                title="Objet introuvable",
                description="Vous ne possédez pas de Token secret à utiliser.",
                color=discord.Color.red()
            )
            return await ctx.send(embed=fail_embed)

        active_tokens = data.shop_item.setdefault("info", {}).setdefault("active_token", {})
        user_key = str(user_id)
        token_expiry = active_tokens.get(user_key)
        current_time = int(time.time())
        if token_expiry is not None and token_expiry > current_time:
            active_embed = discord.Embed(
                title="Token déjà actif",
                description=f"Vos achats quotidiens restent gratuits jusqu'à <t:{int(token_expiry)}:R>.",
                color=discord.Color.orange()
            )
            return await ctx.send(embed=active_embed)

        await Cf.remove(user_id, item, "obj", "bag")
        token_expiry = current_time + (14 * 24 * 60 * 60)
        active_tokens[user_key] = token_expiry
        data.save_json("./files/shop.json", data.shop_item)

        success_embed = discord.Embed(
            title="Token activé",
            description=f"Vos achats quotidiens sont gratuits jusqu'à <t:{token_expiry}:R>.",
            color=discord.Color.green()
        )
        return await ctx.send(embed=success_embed)

# Cog setup function
async def setup(bot):
    await bot.add_cog(Equip(bot))