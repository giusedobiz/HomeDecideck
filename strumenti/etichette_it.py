"""Object labels in Italian for the models that only read English (Detect): a vocabulary of common objects (the 80 COCO
classes and others), singular and plural. A word that is not there goes through as it is (so labels already in English
stay as they are written). It is not a block.

    in_inglese(["persona", "auto rossa"]) -> (["person", "red car"], {"person": "persona", "red car": "auto rossa"})"""
import re

from lingua import language

__all__ = ["VOCABOLARIO", "in_inglese"]

_COPPIE = """
persona persone uomo uomini donna donne bambino bambini gente=person|person|man|men|woman|women|child|children|people
bicicletta biciclette bici=bicycle|bicycles|bicycle
auto macchina macchine automobile automobili=car|car|car|cars|car|cars
moto motocicletta motociclette=motorcycle|motorcycle|motorcycles
aereo aerei=airplane|airplanes
autobus pullman=bus|bus
treno treni=train|trains
camion=truck
barca barche nave navi=boat|boats|ship|ships
semaforo semafori=traffic light|traffic lights
idrante=fire hydrant
stop=stop sign
parchimetro=parking meter
panchina panchine=bench|benches
uccello uccelli=bird|birds
gatto gatti=cat|cats
cane cani=dog|dogs
cavallo cavalli=horse|horses
pecora pecore=sheep|sheep
mucca mucche=cow|cows
elefante elefanti=elephant|elephants
orso orsi=bear|bears
zebra zebre=zebra|zebras
giraffa giraffe=giraffe|giraffes
zaino zaini=backpack|backpacks
ombrello ombrelli=umbrella|umbrellas
borsa borse borsetta=handbag|handbags|handbag
cravatta=tie
valigia valigie=suitcase|suitcases
frisbee=frisbee
sci=skis
snowboard=snowboard
palla pallone palloni=ball|ball|balls
aquilone=kite
mazza=baseball bat
guanto=glove
skateboard=skateboard
tavola da surf=surfboard
racchetta=tennis racket
bottiglia bottiglie=bottle|bottles
bicchiere bicchieri=glass|glasses
calice=wine glass
tazza tazze=cup|cups
forchetta forchette=fork|forks
coltello coltelli=knife|knives
cucchiaio cucchiai=spoon|spoons
ciotola ciotole=bowl|bowls
banana banane=banana|bananas
mela mele=apple|apples
panino panini=sandwich|sandwiches
arancia arance=orange|oranges
broccolo broccoli=broccoli|broccoli
carota carote=carrot|carrots
hot dog=hot dog
pizza pizze=pizza|pizzas
ciambella ciambelle=donut|donuts
torta torte=cake|cakes
sedia sedie=chair|chairs
divano divani=couch|couches
pianta piante=plant|plants
letto letti=bed|beds
tavolo tavoli tavola=table|tables|table
gabinetto water=toilet|toilet
televisore tv televisione=tv|tv|tv
computer portatile laptop=laptop|laptop|laptop
mouse=mouse
telecomando=remote control
tastiera=keyboard
telefono cellulare smartphone=phone|phone|phone
microonde=microwave
forno=oven
tostapane=toaster
lavandino=sink
frigorifero frigo=refrigerator|refrigerator
libro libri=book|books
orologio orologi=clock|clocks
vaso vasi=vase|vases
forbici=scissors
orsacchiotto peluche=teddy bear|teddy bear
asciugacapelli phon=hair dryer|hair dryer
spazzolino=toothbrush
casco caschi=helmet|helmets
occhiali=glasses
cappello cappelli=hat|hats
scarpa scarpe=shoe|shoes
maglietta magliette=t-shirt|t-shirts
giacca=jacket
faccia volto viso=face|face|face
mano mani=hand|hands
porta porte=door|doors
finestra finestre=window|windows
lampada lampade=lamp|lamps
albero alberi=tree|trees
fiore fiori=flower|flowers
casa case=house|houses
edificio edifici=building|buildings
strada=road
cartello cartelli=sign|signs
targa targhe=license plate|license plates
scatola scatole pacco pacchi=box|boxes|package|packages
documento documenti=document|documents
scontrino=receipt
logo=logo
monitor schermo=monitor|screen
penna penne=pen|pens
chiave chiavi=key|keys
portafoglio=wallet
"""


def _vocabolario():
    out = {}
    for riga in _COPPIE.strip().splitlines():
        sinistra, destra = riga.split("=")
        destre = destra.split("|")
        # "tavola da surf" and the like: words with spaces, written one per line
        parole = [sinistra] if len(destre) == 1 and " " in sinistra else sinistra.split()
        for i, parola in enumerate(parole):
            out[parola] = destre[min(i, len(destre) - 1)]
    return out


VOCABOLARIO = _vocabolario()
_COLORI = {"rosso": "red", "rossa": "red", "rossi": "red", "rosse": "red", "blu": "blue", "verde": "green",
           "verdi": "green", "giallo": "yellow", "gialla": "yellow", "nero": "black", "nera": "black", "neri": "black",
           "bianco": "white", "bianca": "white", "bianchi": "white", "grigio": "gray", "grigia": "gray",
           "arancione": "orange", "rosa": "pink", "viola": "purple", "marrone": "brown", "piccolo": "small",
           "piccola": "small", "grande": "large", "aperta": "open", "aperto": "open", "chiusa": "closed",
           "chiuso": "closed"}
# Italian words that mean something else in English: with the program in English they are not translated
_ANCHE_INGLESI = {"water", "cane"}


def _una(etichetta):
    e = etichetta.strip()
    basso = e.lower()
    if basso in VOCABOLARIO:
        return e if basso in _ANCHE_INGLESI and language() == "en" else VOCABOLARIO[basso]
    parole = re.split(r"\s+", basso)
    nomi = [VOCABOLARIO.get(p) for p in parole]
    if any(nomi) and all(n or p in _COLORI for p, n in zip(parole, nomi)):
        # "auto rossa" -> "red car": the adjectives go first, as in English
        return " ".join([_COLORI[p] for p, n in zip(parole, nomi) if not n] + [n for n in nomi if n])
    return e


def in_inglese(etichette):
    """(labels in English, {english: original}); two labels that become the same stay one."""
    fuori, ritorno = [], {}
    for e in etichette:
        en = _una(e)
        if en.lower() not in (x.lower() for x in fuori):
            fuori.append(en)
            ritorno[en] = e
    return fuori, ritorno
