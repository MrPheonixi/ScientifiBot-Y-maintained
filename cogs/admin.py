import discord
from discord.ext import commands
from discord.ext.commands import Context
from discord import app_commands
import os
import bot_package.Custom_func as Cf
import bot_package.Check as Check
import bot_package.data as data
import bot_package.economy as eco
import json

from typing import Literal
import time
import io
import httpx



async def class_autcomplete(interaction : discord.Interaction, current : str) -> list[app_commands.Choice[str]] :
    choices = ["Shiny", "Boss", "Divinité / Enma", "Légendaire", "Spécial", "S", "A", "B", "C", "D", "E", "objet", "pièce", "json-mod", "claim", "Halloween", "Noël", "St-Valentin", "Printemps", "Pâques", "Estival","Automne", "Autre"]
    list = [
        app_commands.Choice(name=choices, value=choices)
        for choices in choices if current.lower() in choices.lower()
    ]
    list.append(app_commands.Choice(name="Trésor (yokai)", value="Trésor"))
    list.append(app_commands.Choice(name="Trésor (objet)", value="trésor"))
    return list

async def event_autcomplete(interaction : discord.Interaction, current : str) -> list[app_commands.Choice[str]] :
    choices = ["Halloween", "Noël", "St-Valentin", "Printemps", "Pâques", "Estival","Automne", "Hivernal"]
    list = [
        app_commands.Choice(name=choices, value=choices)
        for choices in choices if current.lower() in choices.lower()
    ]
    return list

#Bot admin commands
class Admin_command(commands.Cog):
    """
    Commande d'administration. Utilisable seulement par l'équipe de développement.

    """
    
    
    
    
    def __init__(self, bot:commands.Bot):
        self.bot = bot
        self.last_top = 0
        self.all_top={
            "Complétion":[],
            "Points":[]
        }

    
    
    
    @commands.hybrid_command(name="admin_post_inventory")
    @Check.is_in_dev_team()
    async def post_inventory(self, ctx: commands.Context):
        """
        Envoie tout le contenu des Médalliums vers l'API externe.
        """
        if str(os.getenv("API_CONNECT", "")).strip().lower() not in {"1", "true", "yes", "on"}:
            return await ctx.send("L'API n'est pas activée (API_CONNECT=false).", ephemeral=True)

        await ctx.defer()

        all_users = await Cf.get_all_player_ids()
        inventory_entries = []

        for user_id in all_users:
            user = self.bot.get_user(int(user_id)) or await self.bot.fetch_user(int(user_id))
            await Cf.api_sync_user(user_id, user.name)

            inv = await Cf.get_inv(user_id)
            for key, value in inv.items():
                if key in {"claim", "last_claim"}:
                    continue
                if not isinstance(value, list) or len(value) < 2:
                    continue
                rang = value[0]
                quantity = value[1] if isinstance(value[1], int) else 1
                inventory_entries.append({
                    "user_id": user_id,
                    "yokai": key,
                    "rang": rang,
                    "quantite": quantity,
                })

        if not inventory_entries:
            return await ctx.send("Aucun contenu d'inventaire à envoyer.", ephemeral=True)

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{Cf.url}/ingest",
                headers=Cf.headers,
                json={"inventaire": inventory_entries},
                timeout=20,
            )
            response.raise_for_status()

        return await ctx.send(f"✅ {len(inventory_entries)} entrées d'inventaire envoyées à l'API pour {len(all_users)} utilisateur(s).", ephemeral=True)

    @commands.hybrid_command(name="admin_top")
    @Check.is_in_dev_team()
    async def top(self, ctx:commands.Context, category:Literal["Points", "Complétion"]):
        """
        New ✨! Affiche le top 10 du bot
        """
        
        #defer cause the actualisation takes a long time
        await ctx.defer()
        
        guild = ctx.message.guild
        if guild is None:
            return await ctx.send("Cette commande ne peut être utilisée que dans un serveur !", ephemeral=True)

        limit = 10

        if time.time() - self.last_top >= 120:
            self.last_top=time.time()
            
            self.all_top["Complétion"].clear()
            self.all_top["Points"].clear()
            
            ids = await Cf.get_all_player_ids()
            member_data = []

            for id in ids:
                inv = await Cf.get_inv(id)
                if inv == {}:
                    inv = data.default_medallium.copy()

                total_points = 0
                total_yokai = 0
                claimed_yokai = 0
                for cls, pts in data.class_to_point.items():
                    count = inv.get(cls, 0)
                    total_points += count * pts
                    total_yokai += data.list_len.get(cls, 0)
                    claimed_yokai += count

                completion = (claimed_yokai / total_yokai * 100) if total_yokai > 0 else 0

                self.all_top["Complétion"].append((id,completion))
                self.all_top["Points"].append((id,total_points))



        to_sort = self.all_top[category]
        sorted_data = sorted(to_sort, key=lambda x: x[1], reverse=True)
        if category == "Points":
            title = f"Top {limit} par points 🏆"
        elif category == "Complétion":
            title = f"Top {limit} par complétion 💯"

        top_limit = min(limit, len(sorted_data))
        top_list = sorted_data[:top_limit]

        description = ""
        for idx, mdata in enumerate(top_list, start=1):

            member = await self.bot.fetch_user(mdata[0])
            
            member_name = member.name
            if category == "Points":
                description += f"**{idx}. {member_name}** — {mdata[1]} points\n"
            else:
                description += f"**{idx}. {member_name}** — {mdata[1]:.2f}% complété\n"

        embed = discord.Embed(title=title, description=description, color=discord.Color.gold())
        return await ctx.send(embed=embed)
 
    @commands.hybrid_command(name="reset")
    @Check.is_in_dev_team()
    async def reset(self, ctx : commands.Context, input_id : discord.User):
        """
        Reset le Médallium et la sacoche de l'utilisateur donné.
        """
        #keep only the id
        input_id = input_id.id

        #is the input id fine ?
        try:
            int(input_id)
        except :
            error_embed = discord.Embed(
                title="Merci de fournir un identifiant corect !",
                color= discord.Color.red()
            )
            return await ctx.send(embed=error_embed)
        
        brute_inventory = await Cf.get_inv(input_id)
        brute_bag = await Cf.get_bag(input_id)
        
        
        #empt the inv/bag and send the message
        brute_inventory = {}
        brute_bag = {}
        await Cf.save_inv(brute_inventory, input_id)
        await Cf.save_bag(brute_bag, input_id)
        sucess_embed = discord.Embed(
            title="Le Médallium et la sacoche de cet utilisateur a été vidé !",
            color= discord.Color.green()
        )
        #Log
        return await ctx.send(embed=sucess_embed)
            
                    
            
    @commands.hybrid_command(name="dailyclear")
    @Check.is_in_dev_team()
    async def dailyclear(self, ctx: commands.Context, target: str):
        """
        Efface les récompenses quotidiennes pour tous les utilisateurs.
        """
        if target == "me":
            if ctx.author.id in data.daily_people["people"]:
                index = data.daily_people["people"].index(ctx.author.id)
                del data.daily_people["people"][index]
                return await ctx.send("tu a bien été oubliez de la liste")
            else:
                return await ctx.send("Vous n'êtes pas dans la liste")
        elif target == "all":
            data.daily_people["people"].clear()
            return await ctx.send(" tout les personnes qui on effectuer le daily on été oublié")
        else:
            try:
                target_id = int(target)
            except:
                return await ctx.send(f"Merci de fournir un identifiant corect !\n(me, all ou un id)")
            if target_id not in data.daily_people["people"]:
                return await ctx.send(f"L'id {target_id} n'est pas dans la liste")
            index = data.daily_people["people"].index(target_id)
            del data.daily_people["people"][index]
            return await ctx.send(f"l'id {target_id} a bien été oubliez de la liste")

    @commands.hybrid_command(name="sondage_reset")
    @Check.is_in_dev_team()
    async def sondage_reset(self, ctx: commands.Context):
        """
        Oublie les participants du sondage du jour et remet uniquement les comptes à zéro.
        Ne fait pas avancer au jour suivant et ne modifie pas le stage en cours.
        """
        sondage_data = data.open_json("./files/sondage.json")
        sondage_data["today_user"] = []
        sondage_data["choice1"] = 0
        sondage_data["choice2"] = 0
        data.save_json("./files/sondage.json", sondage_data)
        return await ctx.send("Le sondage a bien été remis à zéro : participants oubliés et compteurs nettoyés, sans avancer le cycle.", ephemeral=True)
            
    @commands.hybrid_command(name="statistique")
    @Check.is_in_dev_team()
    async def statistique(self, ctx : commands.Context, advanced:str = None):
        """
        Donne des info sur les Medalliums/sacoches et autre informations sur les utilisateurs du bot
        """
        
        total_user_md = 0
        total_size_md = 0
        
        total_user_bag = 0
        total_size_bag = 0
        
        #Medallium part
        for dirpath, _, filenames in os.walk("./files/inventory"):
            for f in filenames:
                fp = os.path.join(dirpath, f)
                # skip if it is symbolic link
                if not os.path.islink(fp) and f.endswith(".json"):
                    total_user_md += 1
                    total_size_md += os.path.getsize(fp)
                    
        #Bag part
        for dirpath, _, filenames in os.walk("./files/bag"):
            for f in filenames:
                fp = os.path.join(dirpath, f)
                # skip if it is symbolic link
                if not os.path.islink(fp) and f.endswith(".json"):
                    total_user_bag += 1
                    total_size_bag += os.path.getsize(fp)
        
        
        #mk the embed
        stats_embed = discord.Embed(color=discord.Color.green(), title="Voici les stats de l'inventaire :")
        stats_embed.add_field(name="Le nombre d'utilisateurs qui ont un inventaire :", value=f"`{total_user_md}` utilisateurs", inline=False)
        stats_embed.add_field(name="Taille du dossier `inventory`", value=f"`{total_size_md}` octets", inline=False)
        stats_embed.add_field(name="--------------------",value="")
        stats_embed.add_field(name="Le nombre d'utilisateurs qui ont une sacoche :", value=f"`{total_user_bag}` utilisateurs", inline=False)
        stats_embed.add_field(name="Taille du dossier `bag`", value=f"`{total_size_bag}` octets", inline=False)
        if advanced == None:
            return await ctx.send(embed=stats_embed)
        else:
            stats_embed.set_footer(text="partie 1/2")
            await ctx.send(embed=stats_embed)
        
        # Calculate total yokai
        total_yokai = 0
        ranks = ["E", "D", "C", "B", "A", "S", "LegendaryS", "treasureS", "SpecialS", "DivinityS", "Boss", "Shiny"]
        for dirpath, _, filenames in os.walk("./files/inventory"):
            for f in filenames:
                fp = os.path.join(dirpath, f)
                if not os.path.islink(fp) and f.endswith(".json"):
                    f = f.removesuffix(".json")
                    medallium = await Cf.get_inv(f)
                    for rank in ranks:
                        if rank in medallium:
                            total_yokai += medallium[rank]

        total_money=0
        for user in data.MONEY_DATA:
            total_money += data.MONEY_DATA[user]

        statis_embed = discord.Embed(color=discord.Color.green(), title="Voici les stats avancées")
        statis_embed.add_field(name="Totals de yo-kai en circulation", value=f"`{total_yokai}` yo-kai")
        statis_embed.add_field(name="Totals d'orbes en circulation", value=f"{total_money} orbes")
        activation_count = int(data.terrheure.get("stats", {}).get("activation_time", 0))
        statis_embed.add_field(name="nombre d'activation de la terrheure", value=f"{activation_count} Terrheure ont déjà été activé")
        statis_embed.set_footer(text="partie 2/2")
        return await ctx.send(embed=statis_embed)



    
    @commands.hybrid_command(name="avent")
    @Check.is_in_dev_team()
    async def avent(self,ctx : commands.context):
        """Donne des infos sur l'évènement."""
        avent_data = data.open_json(str("./files/avent.json"))
        user = data.open_json(str("./files/avent_user_cooldown.json"))
        total_user = len(user.keys())
        stats_embed = discord.Embed(color=discord.Color.green(), title="Voici les stats de l'évènement Avent :")
        stats_embed.add_field(name="Le nombre d'utilisateurs ayant reçu une récompense :", value=f"`{total_user}` utilisateurs", inline=False)
        for day in avent_data["user_day"] :
            stats_embed.add_field(name=f"jour {day} :", value=f"`{avent_data['user_day'][day]}` utilisateurs", inline=False)
        return await ctx.send(embed=stats_embed)
        



        
    @commands.hybrid_command(name="economie_mod")
    @Check.is_in_dev_team()
    async def economie_mod(self, ctx : commands.context, input_id:discord.User,methode:Literal["add","set","reset","del"],amount=0):
        if not methode in ["add","set","reset","del"]:
            return await ctx.send("Merci d'utiliser une méthode valide ! (add, set, reset, del)", ephemeral=True)
        if ctx.guild is None:
            return await ctx.send("Cette commande doit être utilisée dans un serveur.", ephemeral=True)
        elif ctx.guild.get_member(input_id.id) is None:
            return await ctx.send("Merci de fournir un identifiant utilisateur valide.", ephemeral=True)
        else:
            if methode == "add" :
                await eco.add(input_id.id, amount)
                self.bot.logger.warning(msg=f'{ctx.author.name} gave {amount} orb to {input_id}')
                return await ctx.send(f"{amount} orbe on été ajouté au compte de <@{input_id}>.")
            if methode == "set":
                await eco.reset(input_id.id)
                await eco.add(input_id.id,amount)
                self.bot.logger.warning(msg=f'{ctx.author.name} as set the wallet of {input_id} to {amount}')
                return await ctx.send(f"Le compte de <@{input_id}> a été mis à {amount} orbe.")
            if methode == "reset":
                await eco.reset(input_id.id)
                
                self.bot.logger.warning(msg=f'{ctx.author.name} as reset the wallet of {input_id}')
                return await ctx.send(f"Le compte de <@{input_id.id}> a été réinitialisé à 0 orbe.")
            if methode == "del":
                await eco.del_info(input_id.id)
                self.bot.logger.warning(msg=f'{ctx.author.name} deleted the wallet info of {input_id}')
                return await ctx.send(f"Les informations économiques de <@{input_id}> ont été supprimées.")

      
    @commands.hybrid_command(name="give")
    @Check.is_in_dev_team()
    @app_commands.autocomplete(rang=class_autcomplete)
    async def give(self, ctx : commands.Context, input_id : str, yokai : str, rang : str, where:Literal["bag","medallium"], rank_orbe: bool = False, number : str = '1'):
        """
        Give un Yo-kai/Pièce/Trésor/Objet à un utilisateur donné.
        `.give <id de l'utilisateur> <nom> <rang> <bag/medallium> <orbe:True/False> <quantité>`
        
        Dans le cas où le rang est "json-mod":
        `.give <id de l'utilisateur> <Valeur> json-mod <bag/medallium> <valeur de la clée>`
        ⚠️ ** N'utilisez ce mode qui si vous savez ce que vous faites !**
        """
        if input_id.startswith("m"):
            input_id = input_id[1:]
            try:
                message = await ctx.channel.fetch_message(input_id)
            except discord.NotFound:
                return await ctx.send("Message introuvable dans ce salon.", ephemeral=True)
            except discord.Forbidden:
                return await ctx.send("Je n'ai pas la permission de lire ce message.", ephemeral=True)
            except discord.HTTPException:
                return await ctx.send("Erreur lors de la récupération du message.", ephemeral=True)

            mentions = message.mentions
            for user in mentions:
                input_id = ",".join(str(user.id))
            
        input_id_c = input_id.split(", ")
        del input_id
        input_ids = []
        
        try:
            for id in input_id_c:
                input_ids.append(int(id))
        except :
            error_embed = discord.Embed(
                title="Merci de verifier que vous utilisez le bon format :",
                description="`input_id: id1, id2, id3` ou `input_id: id1`",
                color= discord.Color.red()
            )
            return await ctx.send(embed=error_embed)
        
        sucess_embed = discord.Embed(title=f"Votre action de give a été exécutée, voici le bilan:",
                                            color=discord.Color.green(),
                                            description=""
                                            )
        
        # loop through the ids
        for input_id in input_ids:
            #get the inv or the bag:
            if where == "bag":
                inv = await Cf.get_bag(input_id)
                default_inv = data.default_bag.copy()
                async def save_inv(data, id):
                    await Cf.save_bag(data=data, id=id)
                
            elif where == "medallium":
                inv = await Cf.get_inv(input_id)
                default_inv = data.default_medallium.copy()
                async def save_inv(data, id):
                    await Cf.save_inv(data=data, id=id)
                
            else:
                error_embed = discord.Embed(
                    title="Merci de fournir une localisation (where) correcte!",
                    description="Soit `bag` soit `medallium`.",
                    color= discord.Color.red()
                )
                return await ctx.send(embed=error_embed)
            
            #format the number :
            try :
                number = int(number)
            except :
                pass
            
            
            #First, verify if the command is used to mod the inv .json directly
            if rang == "json-mod" :
                #verify if the inv is empty :
                if inv == {}:
                    inv = default_inv
                #now, mod the json as asked
                inv[yokai] = number
                await save_inv(inv, input_id)
                sucess_embed.add_field(name=f"La valeur `{yokai}` a été modifié sur `{number}` dans le {where} de `<@{input_id}>`",
                                       value="--------------") 
                self.bot.logger.warning(msg=f"{ctx.author.name} a utilisé le /give sur l'id {input_id}, en mode json-mod, dans le {where}")
                continue

                        
            
            if rang == "claim":
                #In case they are trying to give claims
                
                inv = await Cf.get_inv(input_id)
                
                if inv == {}:
                    inv = data.default_medallium.copy()

                inv["claim"] = number
                await save_inv(inv, input_id)
                sucess_embed.add_field(name=f"`<@{input_id}>` a reçu {number} claims",
                                       value="--------------")
                self.bot.logger.warning(msg=f"{ctx.author.name} a utilisé le /give sur l'id {input_id}, il a donné {number} claims")
                continue

            
            
            
            #so, now that we know that the command is used to give a yokai, we have to: 
            # format the input:
            try :
                number = int(number)
            
            except :
                error_embed = discord.Embed(
                        title="La quantité fournie n'est pas valide.",
                        description="Merci de verifier si la commande est utilisée de manière valide (`/help Admin_command`)",
                        color= discord.Color.red()
                    )
                return await ctx.send(embed=error_embed)
            
            
            
            
            
            
            #Verify if the class (rang) is fine :
            class_name = rang
            class_id = await Cf.classid_to_class(class_name, True)
            if class_id == "" :
                #if the class does not exist, it return "" and we can catch it
                error_embed = discord.Embed(
                    title="Le rang fourni n'est pas valide.",
                    description="Merci de verifier si la commande est utilisée de manière valide (`/help Admin_command`)",
                    color= discord.Color.red()
                )
                return await ctx.send(embed=error_embed)
            
            if class_id in ["coin", "obj", "treasure"] and where == "medallium":
                #Check if the class is valid for the place choosen (medallium)
                error_embed = discord.Embed(
                    title="Le rang fourni n'est pas valide.",
                    description="Il ne fait pas partie des rang suportés dans le médallium",
                    color= discord.Color.red()
                )
                return await ctx.send(embed=error_embed)
            
            if not class_id in ["coin", "obj", "treasure"] and where == "bag":
                #Check if the class is valid for the place choosen (bag)
                error_embed = discord.Embed(
                    title="Le rang fourni n'est pas valide.",
                    description="Il ne fait pas partie des rang suportés dans le bag",
                    color= discord.Color.red()
                )
                
                return await ctx.send(embed=error_embed)
            

            
            
            
            #Verify if the input id has an inventory file :
            if inv == {}:
                #set the inv to the default
                inv = default_inv
                
                inv[yokai] = [class_id]
                
                inv[class_id] = 1
                if not number == 1 :
                    inv[yokai].append(int(number))
                await save_inv(data=inv, id=input_id)
                
            else :
                #we have to verify :
                # 1. If the yokai is already in the inv
                # 2. If yes, if there is already many oh this yokai
                # and we do it in range(number) to give several yokai
                for i in range(number) :
                    try:
                        inv[yokai]
                        try:
                            #stack the yokai
                            inv[yokai][1] += 1
                            # give orb if the argument is true
                            if rank_orbe:
                                await eco.add_rank_orbe(input_id,rang)
                        except :
                            #return an exception if the yokai was not stacked
                            #so we know there is only one and we can add the mention of two yokai ( .append(2) )
                            inv[yokai].append(2)
                    except KeyError:
                        #return an exception if the yokai was not in the inv
                        #add it
                        inv[yokai] = [class_id]
                        #add one more to the yokai count of the coresponding class
                        try:
                            inv[class_id] += 1
                        except:
                            inv[class_id] = 1
                            
                    #save the inv
                    await save_inv(data=inv, id=input_id)

            if where == "medallium":
                target_user = self.bot.get_user(input_id)
                await Cf.api_post_inventaire(input_id,yokai,class_id,number,target_user.name if target_user else None,)

            sucess_embed.add_field(
                name=f'Yo-Kai ajouté(s) {"au Médallium" if where == "medallium" else "à la sacoche"} de {input_id}',
                value=f"**{yokai}** de rang **{rang}**\n> quantité : {number}\n----------------"
            )
            self.bot.logger.warning(msg=f"{ctx.author.name} a utilisé le /give sur l'id {input_id} // yokai : {yokai} // rang : {rang} // x{number}")

        return await ctx.send(embed=sucess_embed)
                
                
    
    
    
 
    @commands.hybrid_command(name="remove")
    @Check.is_in_dev_team()
    @app_commands.autocomplete(rang=class_autcomplete)
    async def remove(self, ctx : commands.Context, input_id : str, yokai : str, rang : str, where:Literal["bag","medallium"], number : int = 1): 
        """
        Remove un Yo-kai à un utilisateur donné.
        `.remove <id de l'utilisateur> <nom> <rang> <bag/medallium> <quantité>`
        """
        
        
        #first of all, format the input:
        #is the input id fine ?
        try:
            input_id = int(input_id)
        except :
            error_embed = discord.Embed(
                title="Merci de fournir un identifiant corect !",
                color= discord.Color.red()
            )
            return await ctx.send(embed=error_embed)
        
        
        
         #get the inv or the bag:
        if where == "bag":
            inv = await Cf.get_bag(input_id)
            default_inv = data.default_bag.copy()
            async def save_inv(data, id):
                await Cf.save_bag(data=data, id=id)
            
        elif where == "medallium":
            inv = await Cf.get_inv(input_id)
            default_inv = data.default_medallium.copy()
            async def save_inv(data, id):
                await Cf.save_inv(data=data, id=id)
            
        else:
            error_embed = discord.Embed(
                title="Merci de fournir une localisation (where) correcte!",
                description="Soit `bag` soit `medallium`.",
                color= discord.Color.red()
            )
            return await ctx.send(embed=error_embed)
        
        
        
        
        #Verify if the class (rang) is fine :
        class_name = rang
        class_id = await Cf.classid_to_class(class_name, True)
        
        if class_id in ["coin", "obj", "treasure"] and where == "medallium":
            #Check if the class is valid for the place choosen (medallium)
            error_embed = discord.Embed(
                title="Le rang fourni n'est pas valide.",
                description="Il ne fait pas partie des rang suportés dans le médallium",
                color= discord.Color.red()
            )
            return await ctx.send(embed=error_embed)
        
        if not class_id in ["coin", "obj", "treasure"] and where == "bag":
            #Check if the class is valid for the place choosen (bag)
            error_embed = discord.Embed(
                title="Le rang fourni n'est pas valide.",
                description="Il ne fait pas partie des rang suportés dans le bag",
                color= discord.Color.red()
            )
            
            return await ctx.send(embed=error_embed)
        
        
        #Verify if the input id has an inventory file :
        if inv == {}:
            error_embed = discord.Embed(
                title=f"Ce Yo-kai n'est pas dans le Médallium de {input_id}",
                description="Merci de vérifier si la commande est utilisée de manière valide (`/help Admin_command`)",
                color= discord.Color.red()
            )
            return await ctx.send(embed=error_embed)
            
        else :
            #we have to verify :
            # 1. If the yokai is already in the inv
            # 2. If yes, if there is already many oh this yokai
            # and we do it in range(number) to delete several yokai
            
            for i in range(number) :
                try :
                    one_more_author = inv[yokai][1] > 1
                
                
                except KeyError:
                    error_embed = discord.Embed(
                        title=f"Cet élément n'est pas dans le {where} de {input_id}",
                        description="Merci de vérifier si la commande est utilisée de manière valide (`/help Admin_command`)",
                        color= discord.Color.red()
                    )
                    return await ctx.send(embed=error_embed)
                
                
                except IndexError :
                    if number - i > 1 :
                        error_embed = discord.Embed(
                            title=f"Vous avez demandé plus de Yo-kai que il n'y en a dans ce {where}.",
                            description=f"Le nombre actuel dans le {where} est : `1`",
                            color= discord.Color.red()
                        )
                        return await ctx.send(embed=error_embed)
                    one_more_author = False
                    
                if one_more_author == True :
                    if number - i > inv[yokai][1] :
                        #return an error if the user want to remove more yokai than there is in the corespondign Medallium
                        error_embed = discord.Embed(
                            title=f"Vous avez demandé plus de Yo-kai que il n'y en a dans ce Médallium.",
                            description=f"Le nombre actuel dans le Médallium est : `{inv[yokai][1]}`",
                            color= discord.Color.red()
                        )
                        return await ctx.send(embed=error_embed)
                        
                        
                    #just remove the mention of several yokai if there are juste two
                    if inv[yokai][1] == 2:
                        inv[yokai].remove(inv[yokai][1])
                    else:
                        inv[yokai][1] -= 1
                            
                else :
                    inv.pop(yokai)
                    inv[class_id] -= 1
                await save_inv(data=inv, id=input_id)
            
        sucess_embed = discord.Embed(
            title=f'Le(s) Yo-Kai a été retiré {"du Médallium" if where == "medallium" else "de la sacoche"} de {input_id}',
            color=discord.Color.green(),
            description=f"**{yokai}** de rang **{rang}** \n> quantité : {number} "
        )
        self.bot.logger.warning(msg=f"{ctx.author.name} a utilisé le /remove sur l'id {input_id}, le yokai {yokai}, la quantité {number}")
        return await ctx.send(embed=sucess_embed)
    
    @commands.hybrid_command(name="export")
    @Check.is_in_dev_team()
    async def export(self, ctx : commands.Context, input_id : str,where:Literal["bag","medallium"]): 
        """
        Export le json brute de l'entrée demandée.
        """
        #make the file path
        if where not in ["bag", "medallium"]:
            return await ctx.send("Merci d'utiliser un \"where\" valide!", ephemeral=True)
        
        path = "./files/bag/" if where == "bag" else "./files/inventory/"
        path += input_id+".json" 
        
        try:
            await ctx.send("Voici le fichier !", file=discord.File(path))
        except Exception as e:
            await ctx.send(f"Error: {e}", ephemeral=True)
            
    
    @commands.hybrid_command(name="import")
    @Check.is_in_dev_team()
    async def import_func(self, ctx : commands.Context, input_id : str, file: discord.Attachment,where:Literal["bag","medallium"]): 
        """
        Import le json brute de l'entrée demandée.
        """
        #make the file path
        if where not in ["bag", "medallium"]:
            return await ctx.send("Merci d'utiliser un \"where\" valide!", ephemeral=True)
        
        path = "./files/bag/" if where == "bag" else "./files/inventory/"
        path += input_id + ".json"
        
        try:
            # Download the file from Discord
            file_content = await file.read()
            
            # Save the file to the specified path
            with open(path, 'wb') as f:
                f.write(file_content)
            
            sucess_embed = discord.Embed(
                title=f"Fichier importé avec succès !",
                description=f"Le fichier a été sauvegardé dans `{path}`",
                color=discord.Color.green()
            )
            self.bot.logger.warning(msg=f"{ctx.author.name} a utilisé le /import sur l'id {input_id} dans le {where}")
            await ctx.send(embed=sucess_embed)
        except Exception as e:
            await ctx.send(f"Erreur: {e}", ephemeral=True)
                
    @commands.hybrid_command(name="log")
    @Check.is_in_dev_team()
    async def log(self, ctx : commands.Context, contenu1:str, contenu2:str = None):
        """
        Log un message dans le fichier de log du bot.
        """
        logfile = "./discord.log"
        results = []
        try:
            with data.open_json("./discord.log") as f:
                for line in f:
                    l = line.rstrip("\n")
                    if contenu2:
                        if contenu1 in l and contenu2 in l:
                            results.append(l)
                    else:
                        if contenu1 in l:
                            results.append(l)
        except FileNotFoundError:
            await ctx.send(f"Fichier de log introuvable: {logfile}")
            return
        except Exception as e:
            await ctx.send(f"Erreur lors de la lecture du fichier de log: {e}")
            return

        if not results:
            await ctx.send("Aucun résultat trouvé.")
            return

        content = "\n".join(results)
        # Discord message length limit ~2000, send as file if too long
        if len(content) > 1900:
            bio = io.BytesIO(content.encode("utf-8"))
            bio.seek(0)
            await ctx.send(file=discord.File(fp=bio, filename="results.txt"))
        else:
            await ctx.send(f"{content}")

    
    
    @commands.hybrid_command(name="start_event")
    @Check.is_in_dev_team()
    @app_commands.autocomplete(event=event_autcomplete)
    async def start_event(self, ctx:commands.Context, event: str):
        """
        Permet de commencer l'évènement spécifié
        """
        current_event = data.current_event["current_event"]
        current_event["current_event"].append(event)
        data.save_json("./files/current_event.json", current_event)
        embed = discord.Embed(
            title = f"Évènement {event} commencé."
        )
        base_proba = [0.4165, 0.2, 0.12, 0.12, 0.08, 0.04, 0.0075, 0.0075, 0.0075, 0.005, 0.0025, 0.0010, 0, 0, 0, 0, 0, 0, 0, 0]
        index_event = {"Halloween":12,"Noël":13,"St-Valentin":14,"Printemps":15,"Pâques":16,"Estival":17,"Automne":18}
        if current_event["current_event"] != []:
            base_proba[8] -= 0.0025
            for event in current_event["current_event"]:
                base_proba[index_event[event]] += 0.0025/len(current_event["current_event"])
        data.proba_list=base_proba
        
        return await ctx.send(embed=embed)
    
    @commands.hybrid_command(name="end_event")
    @Check.is_in_dev_team()
    @app_commands.autocomplete(event=event_autcomplete)
    async def end_event(self, ctx:commands.Context, event: str):
        """
        Permet de terminer l'évènement sélectionné.
        """
        current_event = data.current_event
        current_event["current_event"].remove(event)
        current_event["current_event"] = data.current_event
        data.save_json("./files/current_event.json",current_event)
        embed = discord.Embed(
            title = f"Évènement {event} terminé."
        )
        return await ctx.send(embed=embed)
    
    @commands.hybrid_command(name="event")
    @Check.is_in_dev_team()
    async def event(self, ctx : commands.Context):
        """
        Permet de savoir quel évènement est en cours
        """
        current_event = data.current_event
        events=""
        for event in current_event["current_event"]+current_event["event_sup"]:
            events+=f"{event} "
        embed = discord.Embed(title = f"Event: {events}")

        return await ctx.send(embed=embed)

    @commands.hybrid_command(name="import_event_inv")
    @Check.is_in_dev_team()
    async def import_event_inv(self, ctx : commands.Context,user:discord.Member,file: discord.Attachment):
        file_content = await file.read()
        file_content = json.loads(file_content.decode("utf-8"))
        for objet in file_content["objet"]:
            await Cf.add(user.id,objet,"obj","bag",number=file_content["objet"][objet])
        for coin in file_content["coin"]:
            await Cf.add(user.id,coin,"coin","bag",number=file_content["coin"][coin])
        for yokai in file_content["yokai"]:
            for rang in ["Halloween","S","treasureS","SpecialS","Boss","Shiny"]:
                if yokai in data.yokai_data[rang]["yokai_list"]:
                    yokai_rang=rang
            await Cf.add(user.id,yokai,yokai_rang,"medallium",number=file_content["yokai"][yokai])
        await ctx.send(f"Terminé\n-# oui j'avais la flemme de faire un beau embed")

    
    methode=Literal["view","add","trash"]
    @commands.hybrid_command(name="footer")
    @Check.is_in_dev_team()
    async def footers(self, ctx:commands.Context, method: methode, arg: str = None):
        if method=="view":
            footer=data.bkai_footers
            lines=[f"{i} : {text}" for i, text in enumerate(footer)]
            if not lines:
                lines=["Aucun footer enregistré."]
            text="\n".join(lines)
            view_embed=discord.Embed(
                title="Footer view",
                description=f"voici la liste des footer pour le trash il faut se servir du numéro\n\n{text}",
            )
            return await ctx.send(embed=view_embed)

        elif method=="add":
            if not arg:
                return await ctx.send("merci de fournir le texte du footer")
            footer=data.bkai_footers
            footer.append(arg)
            data.save_json("./files/message/bkai-footer.json",footer)
            return await ctx.send(f"l'élement '{arg}' a bien été ajouté")
        
        elif method=="trash":
            if arg:
                footer=data.bkai_footers
                try:
                    supr=footer.pop(int(arg))
                except ValueError:
                    return await ctx.send("l'index du footer doit être un nombre")
                except IndexError:
                    return await ctx.send("aucun footer ne correspond à cet index")
                data.save_json("./files/message/bkai-footer.json",footer)
                return await ctx.send(f"l'élément '{supr}' a bien été supprimé")
                
            else:
                return await ctx.send("merci de fournir l'index du footer à supprimer")

    methoda=Literal["view","change","trash"]
    @commands.hybrid_command(name="announce_settings")
    @Check.is_in_dev_team()
    async def announce(self, ctx:commands.Context, method: methoda, arg: str = None):
        ann = data.announce
        if method=="change":
            if not arg:
                return await ctx.send("merci de fournir le texte de l'annonce")
            mess=ann["announce"]=arg
            ann["view"]=[]
            data.save_json("./files/message/announce.json",ann)
            return await ctx.send(f"le message a bien était changé ainsi que les stats lié\nMessage :\n{mess}")
        elif method=="trash":
            ann["announce"]=""
            ann["view"]=[]
            data.save_json("./files/message/announce.json",ann)
            return await ctx.send("l'annonce a bien était supprimer est n'est désormais plus visible")
        elif method=="view":
            views=len(ann["view"])
            announcement=ann["announce"]
            mess=f"```{views}``` personne on vue l'annonce \nAnnonce :\n{announcement}"
            return await ctx.send(mess)

    @commands.hybrid_command(name="debug_yokai")
    @Check.is_in_dev_team()
    @app_commands.autocomplete(targetrank=class_autcomplete)
    async def debug_yokai(self, ctx:commands.Context, yk:str, targetrank:str ,user: discord.User = None):
        """Change le rang d'un Yo-kai dans tous les Médalliums, ou celui d'un utilisateur."""
        target_rank_id = targetrank
        if target_rank_id not in data.yokai_data:
            target_rank_id = await Cf.classid_to_class(targetrank, True)
        if target_rank_id not in data.yokai_data:
            return await ctx.send("Le rang fourni n'est pas valide.", ephemeral=True)

        user_ids = [user.id] if user is not None else await Cf.get_all_player_ids()
        if not user_ids:
            return await ctx.send("Aucun Médallium à modifier.", ephemeral=True)

        updates = []
        unchanged = 0
        for user_id in user_ids:
            inv = await Cf.get_inv(user_id)
            if yk not in inv:
                continue

            entry = inv[yk]
            if not isinstance(entry, list) or not entry or entry[0] not in data.yokai_data:
                return await ctx.send(
                    f"Entrée invalide pour **{yk}** dans le Médallium de <@{user_id}>. "
                    "Aucune modification effectuée.",
                    ephemeral=True,
                )

            current_rank_id = entry[0]
            if current_rank_id == target_rank_id:
                unchanged += 1
                continue

            current_count = inv.get(current_rank_id)
            target_count = inv.get(target_rank_id, 0)
            if (
                not isinstance(current_count, int)
                or current_count < 1
                or not isinstance(target_count, int)
                or target_count < 0
            ):
                return await ctx.send(
                    f"Compteurs de rang invalides dans le Médallium de <@{user_id}>. "
                    "Aucune modification effectuée.",
                    ephemeral=True,
                )

            entry[0] = target_rank_id
            inv[current_rank_id] = current_count - 1
            inv[target_rank_id] = target_count + 1
            updates.append((user_id, inv))

        if not updates and not unchanged:
            target = f"de {user.mention}" if user is not None else "des utilisateurs"
            return await ctx.send(f"**{yk}** n'a pas été trouvé dans le Médallium {target}.", ephemeral=True)

        for user_id, inv in updates:
            await Cf.save_inv(inv, user_id)

        self.bot.logger.warning(
            msg=f"{ctx.author.name} a changé le rang de {yk} en {target_rank_id} "
            f"dans {len(updates)} Médallium(s)"
        )
        return await ctx.send(
            f"Rang de **{yk}** changé en **{target_rank_id}** dans "
            f"{len(updates)} Médallium(s)."
            + (f" {unchanged} déjà au rang demandé." if unchanged else "")
        )

    sup_event=Literal["boost_bkai","boost_shop"]
    @commands.hybrid_command(name="start_sup_event")
    @Check.is_in_dev_team()
    async def switch_sup_event(self, ctx:commands.Context,event_arg:sup_event):
        sup_events = data.current_event.setdefault("event_sup", [])
        if event_arg in sup_events:
            sup_events.remove(event_arg)
            texte="supprimé"
        else:
            sup_events.append(event_arg)
            texte="ajouté"
        data.save_json("./files/current_event.json", data.current_event)
        return await ctx.send(f"l'event {event_arg} a bien été {texte}")


            
async def setup(bot : commands.Bot ) -> None:
    await bot.add_cog(Admin_command(bot))
