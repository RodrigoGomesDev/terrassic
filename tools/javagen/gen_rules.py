"""World rules in the style of ARK's "server settings" (docs/REGRAS.md): one table, RULES, is the single source of
the rule keys, their defaults and ranges, the tab they show on in the Rules screen and their texts in the three
languages. Writes common/src/main/java/com/terrassic/config/Rule.java (the enum the game reads) and exposes LANG,
which gen_resources.py merges into the lang files. Run it directly or through gen_resources.py.

Every rule is a multiplier (or a 0..1 level) saved per world (RulesData) and seeded from the defaults in
config/terrassic-world.json when a world is created. 1.0 is the game as designed; the Rules screen edits them.
"""
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
JAVA = os.path.join(ROOT, "common", "src", "main", "java", "com", "terrassic", "config", "Rule.java")

TABS = {  # id: (pt, en, es)
    "general": ("Geral", "General", "General"),
    "breeding": ("Criação", "Breeding", "Cría"),
    "spawning": ("Ecossistema", "Ecosystem", "Ecosistema"),
    "alphas": ("Alfas", "Alphas", "Alfas"),
    "modpack": ("Convivência", "Coexistence", "Convivencia"),
}

# key, tab, default, min, max, step,
#   (pt label, pt tip), (en label, en tip), (es label, es tip)
RULES = [
    ("difficulty", "general", 0.5, 0.0, 1.0, 0.05,
     ("Nível de dificuldade", "Força das criaturas selvagens: 0 = metade da vida e do dano, 0,5 = normal, 1 = uma vez e meia."),
     ("Difficulty level", "Strength of wild creatures: 0 = half health and damage, 0.5 = normal, 1 = one and a half."),
     ("Nivel de dificultad", "Fuerza de las criaturas salvajes: 0 = mitad de vida y daño, 0,5 = normal, 1 = una vez y media.")),
    ("dino_damage", "general", 1.0, 0.1, 5.0, 0.1,
     ("Dano dos dinos", "Dano que as criaturas causam (selvagens e domesticadas)."),
     ("Dino damage", "Damage the creatures deal (wild and tamed)."),
     ("Daño de los dinos", "Daño que causan las criaturas (salvajes y domesticadas).")),
    ("other_mods_prey", "modpack", 0.0, 0.0, 1.0, 1.0,
     ("Caçar bichos de outros mods", "1 = os dinos também caçam animais de outros mods. 0 = não caçam, mas se defendem, defendem o dono e atacam quando você manda. Monstros hostis valem sempre; Pokémon (Cobblemon) nunca."),
     ("Hunt other mods' animals", "1 = the dinos also hunt animals from other mods. 0 = they do not hunt them, but still defend themselves and their owner and attack when you order it. Hostile monsters always count; Pokémon (Cobblemon) never."),
     ("Cazar animales de otros mods", "1 = los dinos también cazan animales de otros mods. 0 = no los cazan, pero se defienden, defienden a su dueño y atacan cuando se lo ordenas. Los monstruos hostiles cuentan siempre; los Pokémon (Cobblemon), nunca.")),
    ("wild_hunt_players", "modpack", 1.0, 0.0, 1.0, 1.0,
     ("Selvagens caçam jogadores", "1 = os predadores selvagens caçam jogadores. 0 = só revidam quando apanham, e desistem se você parar."),
     ("Wild dinos hunt players", "1 = wild predators hunt players. 0 = they only strike back when hit, and give up once you stop."),
     ("Los salvajes cazan jugadores", "1 = los depredadores salvajes cazan jugadores. 0 = solo responden cuando los golpean, y se rinden si paras.")),
    ("spare_pets", "modpack", 0.0, 0.0, 1.0, 1.0,
     ("Poupar bichos dos jogadores", "1 = os dinos não atacam animais com dono (cães, gatos, cavalos) nem bichos com nome de etiqueta."),
     ("Spare players' animals", "1 = the dinos leave alone animals with an owner (dogs, cats, horses) and mobs with a name tag."),
     ("Respetar animales de jugadores", "1 = los dinos no atacan animales con dueño (perros, gatos, caballos) ni bichos con nombre de etiqueta.")),
    ("far_ai_lod", "modpack", 1.0, 0.0, 1.0, 1.0,
     ("IA leve longe dos jogadores", "1 = bichos a mais de 64 blocos de todo jogador escolhem o que fazer 4 vezes menos (alivia o servidor; o que já estão fazendo segue no ritmo normal). 0 = sempre no ritmo normal."),
     ("Lighter AI away from players", "1 = creatures more than 64 blocks from every player choose what to do four times less often (eases the server; what they are already doing runs at the normal pace). 0 = always the normal pace."),
     ("IA ligera lejos de los jugadores", "1 = las criaturas a más de 64 bloques de todo jugador eligen qué hacer cuatro veces menos (alivia el servidor; lo que ya hacen sigue al ritmo normal). 0 = siempre al ritmo normal.")),
    ("spawn_safe_radius", "modpack", 0.0, 0.0, 512.0, 16.0,
     ("Área segura no spawn", "Raio em blocos, em volta do ponto de nascimento do mundo, onde dinos selvagens não aparecem. 0 = desligado."),
     ("Safe area at spawn", "Radius in blocks, around the world spawn point, where wild dinos do not appear. 0 = off."),
     ("Zona segura en el spawn", "Radio en bloques, alrededor del punto de aparición del mundo, donde no aparecen dinos salvajes. 0 = desactivado.")),
    ("player_damage", "general", 1.0, 0.1, 5.0, 0.1,
     ("Dano do jogador", "Dano que os jogadores causam nas criaturas."),
     ("Player damage", "Damage players deal to the creatures."),
     ("Daño del jugador", "Daño que los jugadores causan a las criaturas.")),
    ("structure_damage", "general", 1.0, 0.0, 5.0, 0.1,
     ("Dano de estruturas", "Quanto as criaturas quebram blocos pelo caminho (investidas que abrem a mata). 0 = nunca."),
     ("Structure damage", "How much the creatures break blocks in their way (charges that clear the brush). 0 = never."),
     ("Daño a estructuras", "Cuánto rompen bloques las criaturas a su paso (embestidas que abren el monte). 0 = nunca.")),
    ("player_resistance", "general", 1.0, 0.1, 5.0, 0.1,
     ("Resistência do jogador", "Divide o dano que os jogadores recebem das criaturas. 2 = metade do dano."),
     ("Player resistance", "Divides the damage players take from the creatures. 2 = half the damage."),
     ("Resistencia del jugador", "Divide el daño que los jugadores reciben de las criaturas. 2 = la mitad del daño.")),
    ("dino_resistance", "general", 1.0, 0.1, 5.0, 0.1,
     ("Resistência dos dinos", "Divide o dano que as criaturas recebem. 2 = aguentam o dobro."),
     ("Dino resistance", "Divides the damage the creatures take. 2 = they last twice as long."),
     ("Resistencia de los dinos", "Divide el daño que reciben las criaturas. 2 = aguantan el doble.")),
    ("structure_resistance", "general", 1.0, 0.1, 5.0, 0.1,
     ("Resistência de estruturas", "Divide o dano de estruturas: 2 = as criaturas quebram metade dos blocos."),
     ("Structure resistance", "Divides structure damage: 2 = the creatures break half as many blocks."),
     ("Resistencia de estructuras", "Divide el daño a estructuras: 2 = las criaturas rompen la mitad de los bloques.")),
    ("xp_multiplier", "general", 1.0, 0.0, 10.0, 0.1,
     ("Multiplicador de XP", "Experiência ao abater criaturas e ao criar filhotes."),
     ("XP multiplier", "Experience from slaying creatures and from breeding."),
     ("Multiplicador de XP", "Experiencia al abatir criaturas y al criar.")),
    ("taming_speed", "general", 1.0, 0.1, 10.0, 0.1,
     ("Velocidade de domesticação", "Quanto vale cada porção de comida na doma. 2 = metade da comida."),
     ("Taming speed", "How much each bite of food counts towards taming. 2 = half the food."),
     ("Velocidad de domesticación", "Cuánto vale cada bocado en la doma. 2 = la mitad de la comida.")),
    ("knockout_seconds", "general", 20.0, 10.0, 300.0, 5.0,
     ("Duração do nocaute (s)", "Segundos que um bicho fica desacordado depois do nocaute. Enquanto você dá comida ele não acorda; a erva sonífera e os dardos dão mais tempo."),
     ("Knockout duration (s)", "Seconds an animal stays out after a knockout. It does not wake while you are feeding it; sleep herb and darts add time."),
     ("Duración del noqueo (s)", "Segundos que un animal queda inconsciente tras un noqueo. No despierta mientras le das comida; la hierba somnífera y los dardos dan más tiempo.")),
    ("max_wild_level", "general", 150.0, 30.0, 300.0, 5.0,
     ("Nível máximo selvagem", "Nível mais alto em que uma criatura selvagem pode nascer. Metade nasce até o nível 40; o nível 40 tem a força de antes dos níveis."),
     ("Max wild level", "Highest level a wild creature can be born at. Half are born at level 40 or below; level 40 has the strength from before levels."),
     ("Nivel máximo salvaje", "Nivel más alto con el que puede nacer una criatura salvaje. La mitad nace hasta el nivel 40; el nivel 40 tiene la fuerza de antes de los niveles.")),
    ("tamed_xp", "general", 1.0, 0.0, 10.0, 0.1,
     ("XP dos domesticados", "Experiência que as criaturas domesticadas ganham lutando, levando alguém montado e coletando. 0 = não sobem de nível."),
     ("Tamed XP", "Experience tamed creatures earn fighting, carrying a rider and collecting. 0 = they never level up."),
     ("XP de los domesticados", "Experiencia que ganan las criaturas domesticadas luchando, llevando a alguien montado y recogiendo. 0 = no suben de nivel.")),
    ("level_distance", "general", 1.0, 0.0, 1.0, 1.0,
     ("Níveis por distância", "1 = perto do ponto de nascimento do mundo os selvagens vão só até o nível 30, subindo até o máximo a 3.000 blocos. 0 = qualquer nível em qualquer lugar."),
     ("Levels by distance", "1 = near the world spawn wild creatures only reach level 30, rising to the maximum at 3,000 blocks. 0 = any level anywhere."),
     ("Niveles por distancia", "1 = cerca del punto de aparición del mundo los salvajes solo llegan al nivel 30, subiendo hasta el máximo a 3.000 bloques. 0 = cualquier nivel en cualquier lugar.")),

    ("hatch_speed", "breeding", 1.0, 0.1, 10.0, 0.1,
     ("Velocidade de chocagem", "Quão rápido os ovos racham e chocam."),
     ("Hatching speed", "How fast the eggs crack and hatch."),
     ("Velocidad de eclosión", "Qué tan rápido se agrietan y eclosionan los huevos.")),
    ("maturation_speed", "breeding", 1.0, 0.1, 20.0, 0.1,
     ("Velocidade de crescimento", "Quão rápido os filhotes viram adultos."),
     ("Maturation speed", "How fast the babies grow up."),
     ("Velocidad de crecimiento", "Qué tan rápido crecen las crías.")),
    ("mating_interval", "breeding", 1.0, 0.1, 5.0, 0.1,
     ("Intervalo de acasalamento", "Espera depois de pôr ovos até poder acasalar de novo. 0,5 = metade."),
     ("Mating interval", "Wait after laying eggs before mating again. 0.5 = half."),
     ("Intervalo de apareamiento", "Espera tras poner huevos antes de volver a aparearse. 0,5 = la mitad.")),
    ("food_drain", "breeding", 1.0, 0.0, 5.0, 0.1,
     ("Consumo de comida", "Quão rápido a fome das criaturas esvazia. 0 = nunca sentem fome."),
     ("Food drain", "How fast the creatures' hunger empties. 0 = never hungry."),
     ("Consumo de comida", "Qué tan rápido se vacía el hambre de las criaturas. 0 = nunca tienen hambre.")),
    ("nest_frequency", "breeding", 1.0, 0.0, 5.0, 0.1,
     ("Ninhos selvagens", "Chance de um bando nascer com ninho e de os selvagens acasalarem sozinhos."),
     ("Wild nests", "Chance of a herd spawning with a nest and of wild animals breeding on their own."),
     ("Nidos salvajes", "Probabilidad de que una manada aparezca con nido y de que los salvajes se apareen solos.")),
    ("migration", "breeding", 1.0, 0.0, 5.0, 0.1,
     ("Frequência de migração", "Quão seguido as manadas partem atrás de pasto novo. 0 = não migram."),
     ("Migration frequency", "How often herds set off for new grazing. 0 = they never migrate."),
     ("Frecuencia de migración", "Qué tan seguido parten las manadas en busca de pasto. 0 = no migran.")),

    ("dino_share", "spawning", 0.25, 0.0, 1.0, 0.05,
     ("Dinos no mundo normal", "Fora dos biomas do Cretáceo, a parte dos animais que são dinossauros; o resto é a fauna do Minecraft. 0,25 = um em quatro (três bichos do Minecraft para cada dino). 1 = sem limite."),
     ("Dinos in the normal world", "Outside the Cretaceous biomes, the share of the animals that are dinosaurs; the rest is Minecraft's own fauna. 0.25 = one in four (three Minecraft animals for every dino). 1 = no limit."),
     ("Dinos en el mundo normal", "Fuera de los biomas del Cretácico, la parte de los animales que son dinosaurios; el resto es la fauna de Minecraft. 0,25 = uno de cada cuatro (tres animales de Minecraft por cada dino). 1 = sin límite.")),
    ("predator_spawns", "spawning", 0.4, 0.0, 2.0, 0.05,
     ("Carnívoros", "Quão comuns os carnívoros são perto dos herbívoros. 0,4 = cerca de duas vezes e meia mais raros. 1 = o peso de cada espécie, sem corte."),
     ("Carnivores", "How common the carnivores are next to the herbivores. 0.4 = about two and a half times rarer. 1 = each species' own weight, uncut."),
     ("Carnívoros", "Qué tan comunes son los carnívoros frente a los herbívoros. 0,4 = unas dos veces y media más raros. 1 = el peso de cada especie, sin recorte.")),
    ("spawn_density", "spawning", 1.0, 0.0, 5.0, 0.1,
     ("Densidade de vida", "Controla a reposição de fauna. 0 desliga a reposição; terrestres e marinhos ainda podem nascer naturalmente."),
     ("Wildlife density", "Controls wildlife replenishment. 0 disables replenishment; land and sea creatures may still spawn naturally."),
     ("Densidad de vida", "Controla la reposición de fauna. 0 desactiva la reposición; las criaturas terrestres y marinas aún pueden aparecer naturalmente.")),
    ("land_spawns", "spawning", 1.0, 0.0, 5.0, 0.1,
     ("Terrestres", "Manadas, bandos e predadores em terra."),
     ("Land creatures", "Herds, flocks and predators on land."),
     ("Terrestres", "Manadas, bandadas y depredadores en tierra.")),
    ("flyer_spawns", "spawning", 1.0, 0.0, 5.0, 0.1,
     ("Voadores", "Alvo regional de 4 voadores na densidade 1, com reposição a cada 20 segundos. 0 desliga a reposição do céu."),
     ("Flyers", "Regional target of 4 flyers at density 1, replenished every 20 seconds. 0 disables sky replenishment."),
     ("Voladores", "Objetivo regional de 4 voladores con densidad 1, con reposición cada 20 segundos. 0 desactiva la reposición del cielo.")),
    ("sea_spawns", "spawning", 1.0, 0.0, 5.0, 0.1,
     ("Marinhos", "Répteis marinhos, peixes e tartarugas no mar."),
     ("Sea creatures", "Marine reptiles, fish and turtles in the sea."),
     ("Marinos", "Reptiles marinos, peces y tortugas en el mar.")),
    ("baby_share", "spawning", 1.0, 0.0, 5.0, 0.1,
     ("Filhotes nos bandos", "Quantos filhotes andam junto com os adultos."),
     ("Babies in herds", "How many babies travel with the adults."),
     ("Crías en las manadas", "Cuántas crías andan con los adultos.")),
    ("max_creatures", "spawning", 400.0, 50.0, 2000.0, 10.0,
     ("Limite de criaturas", "Máximo de criaturas selvagens carregadas no mundo (desempenho)."),
     ("Creature limit", "Most wild creatures loaded in the world at once (performance)."),
     ("Límite de criaturas", "Máximo de criaturas salvajes cargadas en el mundo (rendimiento).")),

    # the alphas (docs/ALFAS.md): a bigger, stronger animal of the species with its own coat, rare and far from spawn
    ("alpha_chance", "alphas", 0.5, 0.0, 10.0, 0.1,
     ("Chance de alfa (%)", "Chance de um adulto selvagem que nasce longe do spawn ser um alfa, nas espécies que têm alfa. 0 = sem alfas."),
     ("Alpha chance (%)", "Chance that a wild adult born far from spawn is an alpha, in the species that have one. 0 = no alphas."),
     ("Probabilidad de alfa (%)", "Probabilidad de que un adulto salvaje que nace lejos del spawn sea un alfa, en las especies que lo tienen. 0 = sin alfas.")),
    ("alpha_strength", "alphas", 1.0, 0.5, 3.0, 0.1,
     ("Força dos alfas", "Vida e dano dos alfas selvagens. 2 = o dobro."),
     ("Alpha strength", "Health and damage of wild alphas. 2 = twice as much."),
     ("Fuerza de los alfas", "Vida y daño de los alfas salvajes. 2 = el doble.")),
    ("alpha_taming", "alphas", 1.0, 0.5, 3.0, 0.1,
     ("Dificuldade da doma de alfa", "Torpor e comida que um alfa pede para ser domado. 2 = o dobro."),
     ("Alpha taming difficulty", "Torpor and food an alpha needs to be tamed. 2 = twice as much."),
     ("Dificultad de la doma de alfa", "Torpor y comida que pide un alfa para ser domado. 2 = el doble.")),
    ("alpha_distance", "alphas", 1500.0, 0.0, 5000.0, 100.0,
     ("Distância mínima do spawn", "Nenhum alfa nasce mais perto que isso (em blocos) do ponto de nascimento do mundo. Num mundo Terrassic vale no máximo metade do raio do continente."),
     ("Minimum distance from spawn", "No alpha is born closer than this (in blocks) to the world spawn. In a Terrassic world it is at most half the continent's radius."),
     ("Distancia mínima del spawn", "Ningún alfa nace más cerca que esto (en bloques) del punto de aparición del mundo. En un mundo Terrassic vale como máximo la mitad del radio del continente.")),
    ("alpha_world_cap", "alphas", 4.0, 0.0, 64.0, 1.0,
     ("Alfas no mundo", "Máximo de alfas selvagens vivos no mundo ao mesmo tempo. Sempre no máximo um por espécie a cada 1.024 blocos."),
     ("Alphas in the world", "Most wild alphas alive in the world at once. Never more than one per species within 1,024 blocks."),
     ("Alfas en el mundo", "Máximo de alfas salvajes vivos en el mundo a la vez. Nunca más de uno por especie cada 1.024 bloques.")),
    ("alpha_tameable", "alphas", 1.0, 0.0, 1.0, 1.0,
     ("Alfas podem ser domados", "1 = um alfa pode ser domado por nocaute (só carne nobre). 0 = nunca aceita dono."),
     ("Alphas can be tamed", "1 = an alpha can be tamed by knockout (prime meat only). 0 = it never takes an owner."),
     ("Los alfas se pueden domar", "1 = un alfa se puede domar por noqueo (solo carne de primera). 0 = nunca acepta dueño.")),
    ("alpha_tamed_limit", "alphas", 1.0, 0.0, 10.0, 1.0,
     ("Alfas domados por jogador", "Quantos alfas da mesma espécie cada jogador pode ter. 0 = sem limite."),
     ("Tamed alphas per player", "How many alphas of the same species each player may own. 0 = no limit."),
     ("Alfas domados por jugador", "Cuántos alfas de la misma especie puede tener cada jugador. 0 = sin límite.")),
    ("alpha_announce", "alphas", 0.0, 0.0, 1.0, 1.0,
     ("Avisar quando um alfa cai", "1 = o chat do servidor avisa quando um alfa selvagem morre ou é domado, e por quem."),
     ("Announce fallen alphas", "1 = the server chat tells when a wild alpha dies or is tamed, and by whom."),
     ("Avisar cuando cae un alfa", "1 = el chat del servidor avisa cuando un alfa salvaje muere o es domado, y por quién.")),
]

UI = {  # key suffix: (pt, en, es)
    "title": ("Regras do Terrassic", "Terrassic Rules", "Reglas de Terrassic"),
    "world": ("Regras deste mundo", "Rules of this world", "Reglas de este mundo"),
    "defaults": ("Regras padrão para mundos novos", "Default rules for new worlds", "Reglas por defecto para mundos nuevos"),
    "save": ("Salvar", "Save", "Guardar"),
    "new_world": ("Terrassic", "Terrassic", "Terrassic"),
    "on": ("Sim", "Yes", "Sí"),
    "off": ("Não", "No", "No"),
    "cmd_value": ("%s = %s", "%s = %s", "%s = %s"),
    "cmd_set": ("%s mudou %s para %s", "%s set %s to %s", "%s cambió %s a %s"),
    "cmd_unknown": ("Regra desconhecida: %s", "Unknown rule: %s", "Regla desconocida: %s"),
    "new_world.tip": ("Regras do Terrassic para os mundos novos, a começar por este.",
                      "Terrassic rules for new worlds, starting with this one.",
                      "Reglas de Terrassic para los mundos nuevos, empezando por este."),
    "cancel": ("Cancelar", "Cancel", "Cancelar"),
    "reset": ("Restaurar padrão", "Reset to defaults", "Restablecer"),
    "read_only": ("Só um operador pode mudar as regras deste mundo.", "Only an operator can change the rules of this world.",
                  "Solo un operador puede cambiar las reglas de este mundo."),
    "saved": ("Regras do mundo atualizadas por %s.", "World rules updated by %s.", "Reglas del mundo actualizadas por %s."),
    "denied": ("Você não tem permissão para mudar as regras.", "You are not allowed to change the rules.",
               "No tienes permiso para cambiar las reglas."),
    "button": ("Regras do Terrassic", "Terrassic Rules", "Reglas de Terrassic"),
    "version": ("Valores salvos com o mundo", "Values saved with the world", "Valores guardados con el mundo"),
    "disabled": ("Por enquanto as regras não mudam no jogo: cada mundo fica com as regras com que foi criado (config/terrassic-world.json).",
                 "For now the rules can't be changed in game: each world keeps the rules it was created with (config/terrassic-world.json).",
                 "Por ahora las reglas no se cambian en el juego: cada mundo conserva las reglas con las que fue creado (config/terrassic-world.json)."),
}


def java_const(key):
    return key.upper()


def num(v):
    return f"{float(v)!r}D"


def gen_java():
    tabs = ", ".join(t.upper() for t in TABS)
    lines = [
        "package com.terrassic.config;",
        "",
        "/**",
        " * The world rules (docs/REGRAS.md). GENERATED by tools/javagen/gen_rules.py from its RULES table: edit the table",
        " * there and run the script, do not edit this file. The values live in {@link Rules}, one set per world.",
        " */",
        "public enum Rule {",
    ]
    body = []
    for key, tab, default, lo, hi, step, *_ in RULES:
        body.append(f"    {java_const(key)}(\"{key}\", Tab.{tab.upper()}, {num(default)}, {num(lo)}, {num(hi)}, {num(step)})")
    lines.append(",\n".join(body) + ";")
    lines += [
        "",
        "    /** The tabs of the Rules screen, in order. */",
        "    public enum Tab {",
        f"        {tabs};",
        "",
        "        public String id() {",
        "            return this.name().toLowerCase(java.util.Locale.ROOT);",
        "        }",
        "    }",
        "",
        "    public final String key;",
        "    public final Tab tab;",
        "    public final double defaultValue;",
        "    public final double min;",
        "    public final double max;",
        "    public final double step;",
        "",
        "    Rule(String key, Tab tab, double defaultValue, double min, double max, double step) {",
        "        this.key = key;",
        "        this.tab = tab;",
        "        this.defaultValue = defaultValue;",
        "        this.min = min;",
        "        this.max = max;",
        "        this.step = step;",
        "    }",
        "",
        "    /** The value kept inside the range and snapped to the step. */",
        "    public double clamp(double value) {",
        "        if (Double.isNaN(value)) {",
        "            return this.defaultValue;",
        "        }",
        "        double snapped = Math.round(value / this.step) * this.step;",
        "        return Math.max(this.min, Math.min(this.max, Math.round(snapped * 1000.0D) / 1000.0D));",
        "    }",
        "",
        "    /** Whether the value is a whole number (a count rather than a multiplier). */",
        "    public boolean whole() {",
        "        return this.step >= 1.0D;",
        "    }",
        "",
        "    /** v1.6: a yes/no rule (0 or 1), shown as a button in the Rules screen. */",
        "    public boolean toggle() {",
        "        return this.min == 0.0D && this.max == 1.0D && this.step == 1.0D;",
        "    }",
        "",
        "    public String langKey() {",
        "        return \"rules.terrassic.\" + this.key;",
        "    }",
        "",
        "    public String tipKey() {",
        "        return \"rules.terrassic.\" + this.key + \".tip\";",
        "    }",
        "",
        "    public static Rule byKey(String key) {",
        "        for (Rule r : values()) {",
        "            if (r.key.equals(key)) {",
        "                return r;",
        "            }",
        "        }",
        "        return null;",
        "    }",
        "}",
        "",
    ]
    return "\n".join(lines)


def gen_lang():
    lang = {"pt_br": {}, "en_us": {}, "es_es": {}}
    for tid, (pt, en, es) in TABS.items():
        k = f"rules.terrassic.tab.{tid}"
        lang["pt_br"][k], lang["en_us"][k], lang["es_es"][k] = pt, en, es
    for key, tab, default, lo, hi, step, pt, en, es in RULES:
        for code, (label, tip) in (("pt_br", pt), ("en_us", en), ("es_es", es)):
            lang[code][f"rules.terrassic.{key}"] = label
            lang[code][f"rules.terrassic.{key}.tip"] = tip
    for suffix, (pt, en, es) in UI.items():
        k = f"rules.terrassic.ui.{suffix}"
        lang["pt_br"][k], lang["en_us"][k], lang["es_es"][k] = pt, en, es
    return lang


LANG = gen_lang()


def main():
    keys = [r[0] for r in RULES]
    assert len(keys) == len(set(keys)), "duplicate rule key"
    for key, tab, default, lo, hi, step, *_ in RULES:
        assert tab in TABS, f"{key}: unknown tab {tab}"
        assert lo <= default <= hi, f"{key}: default outside its range"
        assert step > 0, f"{key}: step must be positive"
    text = gen_java()
    old = open(JAVA, encoding="utf-8").read() if os.path.exists(JAVA) else None
    if old != text:
        with open(JAVA, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    print(f"rules: {len(RULES)} rules -> {os.path.relpath(JAVA, ROOT)}")


if __name__ == "__main__":
    main()
