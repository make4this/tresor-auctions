"""Pixel art de CoverCast : personnages, objets et police 3×5, dessinés à la main, pixel par pixel.

Une seule source pour tout le site : la salle des ventes (app/arena/arena.html) reçoit ces
grilles en JSON et les peint sur un canvas ; les pages Streamlit en tirent des SVG (logo,
commissaire-priseur de l'accueil, enchérisseur du jeu). Chaque grille est une liste de lignes de
même longueur ; un caractère = un pixel, « . » = transparent, les autres renvoient à `PALETTE`.
Les enchérisseurs utilisent des chiffres (1 à 6) remplacés par la tenue de chacun (`OUTFITS`).
"""

from __future__ import annotations

from html import escape

PALETTE = {
    "k": "#0A0E16",  # contour
    "K": "#1B2233",  # costume, ombre
    "S": "#27324A",  # costume
    "s": "#3A4866",  # costume, lumière
    "w": "#ECE6D8",  # chemise
    "W": "#FFFFFF",
    "r": "#B4544B",  # rouge (nœud papillon, ruban)
    "R": "#7A3530",
    "f": "#E2AE8A",  # peau
    "F": "#BE8566",
    "h": "#8C929E",  # cheveux gris
    "H": "#C3C8D0",
    "y": "#D9A441",  # laiton
    "Y": "#F2CB6B",
    "o": "#6B4A2A",  # bois
    "O": "#8E6236",
    "n": "#3A2616",
    "p": "#EFE3C8",  # papier
    "P": "#CDBF9F",
}


def _outfit(*colours: str) -> dict[str, str]:
    return dict(zip("123456", colours, strict=True))


# Tenues des enchérisseurs : 1-2 cheveux (ombre, lumière), 3-4 veste, 5-6 peau.
OUTFITS = (
    _outfit("#3B2A1E", "#5C4030", "#1E2B45", "#2D3F63", "#B97E5E", "#E0A882"),
    _outfit("#9C3F28", "#C9603A", "#1F4A3E", "#2D6B59", "#C98C6C", "#EDBB98"),
    _outfit("#14161C", "#2A2E38", "#4E2A45", "#6E3B5E", "#6E4430", "#8E5A40"),
    _outfit("#B88A3A", "#DDB45A", "#3A3F4A", "#565D6B", "#B97E5E", "#E0A882"),
    _outfit("#6F737C", "#A3A8B1", "#4A3422", "#6B4A30", "#A9724F", "#D39A73"),
    _outfit("#2A1B14", "#47302A", "#5A2828", "#7E3A36", "#8A5A40", "#B07650"),
)

# --- Le commissaire-priseur, vu de face, au-dessus de son pupitre (20 × 22) -----------------
AUCTIONEER = [
    "......hhhhhhhh......",
    ".....hHHHHHHHHh.....",
    "....hHHffffffHHh....",
    "....hHffffffffHh....",
    "....hffffffffffh....",
    "....fhhhffffhhhf....",
    "....ffWkffffWkff....",
    "....ffffffFffffff...",
    "....ffhhhhhhhhff....",
    "....FffffkkffffF....",
    ".....FffffffffF.....",
    "......FFffffFF......",
    "..KKKKKwwrrwwKKKKK..",
    ".KKSSKKwrrrrwKKSSKK.",
    ".KSSSSKKwrrwKKSSSSK.",
    "KKSSSSSKKwwKKSSSSSKK",
    "KSSsSSSSKwwKSSSSsSSK",
    "KSSsSSSSKwyKSSSSsSSK",
    "KSSsSSSSSKKSSSSSsSSK",
    "KSSsSSSSSSSSSSSSsSSK",
    "KSSsSSSSSSSSSSSSsSSK",
    "KSSsSSSSSSSSSSSSsSSK",
]
# Bouche et yeux qui bougent : il annonce (bouche ouverte), il cligne des yeux.
AUCTIONEER_TALK = {9: "....FffkRRRRkffF....", 10: ".....FfkRRRRkfF....."}
AUCTIONEER_BLINK = {6: "....ffkkffffkkff...."}

# Bras droit et marteau, trois temps ; (dx, dy) : où le coller par rapport au personnage.
ARM = {
    "rest": (
        (16, 12),
        [
            "SSK.........",
            "SSSK........",
            "KSSSK.......",
            ".KSSSK......",
            "..KSSSKk....",
            "...KSwffk...",
            "....kffoo...",
            ".....kkoo...",
            "......OOOO..",
            "......nnnn..",
        ],
    ),
    "raised": (
        (16, -1),
        [
            "......kOOOk.",
            "......OOOOn.",
            "......nOOn..",
            ".......oo...",
            "......ffo...",
            ".....fffk...",
            ".....wwK....",
            "....KSSK....",
            "....KSSK....",
            "...KSSK.....",
            "...KSSK.....",
            "..KSSK......",
            ".KSSK.......",
            "SSSK........",
        ],
    ),
    "strike": (
        (16, 12),
        [
            "SSK...........",
            "SSSKK.........",
            "KSSSSKK.......",
            ".KKSSSSKK.....",
            "...KKSSSSwf...",
            ".....KKwwff...",
            "........ffo...",
            ".........oo...",
            ".......OOOOO..",
            ".......nnnnn..",
        ],
    ),
}

# --- Les enchérisseurs, vus de dos (16 de large) : une tête, un buste, le dossier de la chaise --
HEADS = {
    "short": [
        "................",
        "................",
        "....11111111....",
        "...1222222221...",
        "..122222222221..",
        "..122222222221..",
        "..112222222211..",
        ".61111111111116.",
        "..111111111111..",
        "...1111111111...",
        "....55666655....",
    ],
    "bald": [
        "................",
        "................",
        "....66666666....",
        "...6666666666...",
        "..666666666665..",
        "..666666666665..",
        "..566666666665..",
        ".51166666666115.",
        "..111111111111..",
        "...1111111111...",
        "....55666655....",
    ],
    "bun": [
        "......1221......",
        ".....122221.....",
        "....11111111....",
        "...1222222221...",
        "..122222222221..",
        "..122222222221..",
        "..112222222211..",
        ".61111111111116.",
        "..111111111111..",
        "...1111111111...",
        "....55666655....",
    ],
    "hat": [
        ".....KKKKKK.....",
        "....KKKKKKKK....",
        "...KKKKKKKKKK...",
        "...KKKKKKKKKK...",
        "...RRRRRRRRRR...",
        ".KKKKKKKKKKKKKK.",
        "..111111111111..",
        "..111111111111..",
        ".61111111111116.",
        "...1111111111...",
        "....55666655....",
    ],
    "curly": [
        "................",
        "....1.11.11.....",
        "...121221221....",
        "..12122122121...",
        ".1222212222221..",
        ".1221222122121..",
        "..122221222211..",
        ".61111111111116.",
        "..111111111111..",
        "...1111111111...",
        "....55666655....",
    ],
}
BODY = [
    "...3333333333...",
    "..344444444443..",
    ".33444444444433.",
    "3344444334444433",
    "3444444334444443",
    "3444444334444443",
    "3444444334444443",
]
CHAIR = [
    "nOOOOOOOOOOOOOOn",
    "noooyyyyyyyyooon",
    "noooyYYYYYYYyoon",
    "noooyYYYYYYYyoon",
    "noooyYYYYYYYyoon",
    "noooyyyyyyyyyoon",
    "nnnnnnnnnnnnnnnn",
]
CHAIR_TOP = 14  # ligne du dossier, sous la tête (11 lignes) et 3 lignes de buste
PLATE = (5, 1)  # coin des chiffres sur la plaque du dossier
HEAD_ORDER = ("short", "bun", "bald", "curly", "hat", "short")

# Panneau levé, et le bras qui le tient.
PADDLE = [
    "RRRRRRRRRRRRR",
    "RpppppppppppR",
    "RpppppppppppR",
    "RpppppppppppR",
    "RpppppppppppR",
    "RpppppppppppR",
    "RpppppppppppR",
    "RpppppppppppR",
    "RRRRRRRRRRRRR",
    ".....kok.....",
    ".....kok.....",
    ".....kok.....",
]
PADDLE_DIGITS = (3, 2)

# Logo : un marteau d'adjudication sur son socle (16 × 16).
GAVEL = [
    "................",
    "..kkkkkkkkkkkk..",
    ".kyOOOOOOOOOOyk.",
    ".kyOOOOOOOOOOyk.",
    ".kyOOOOOOOOOOyk.",
    "..kkkkkkkkkkkk..",
    ".......kok......",
    ".......kok......",
    ".......kok......",
    ".......kok......",
    ".......kok......",
    ".......kkk......",
    "................",
    "...kkkkkkkkkk...",
    "..knnnnnnnnnnk..",
    "..kkkkkkkkkkkk..",
]

# --- Police 3 × 5 (tableau lumineux, plaques, carton du lot) ---------------------------------
FONT = {
    "0": ["111", "101", "101", "101", "111"],
    "1": ["010", "110", "010", "010", "111"],
    "2": ["111", "001", "111", "100", "111"],
    "3": ["111", "001", "111", "001", "111"],
    "4": ["101", "101", "111", "001", "001"],
    "5": ["111", "100", "111", "001", "111"],
    "6": ["111", "100", "111", "101", "111"],
    "7": ["111", "001", "010", "010", "010"],
    "8": ["111", "101", "111", "101", "111"],
    "9": ["111", "101", "111", "001", "111"],
    "A": ["010", "101", "111", "101", "101"],
    "B": ["110", "101", "110", "101", "110"],
    "C": ["011", "100", "100", "100", "011"],
    "D": ["110", "101", "101", "101", "110"],
    "E": ["111", "100", "110", "100", "111"],
    "F": ["111", "100", "110", "100", "100"],
    "G": ["011", "100", "101", "101", "011"],
    "H": ["101", "101", "111", "101", "101"],
    "I": ["111", "010", "010", "010", "111"],
    "J": ["001", "001", "001", "101", "010"],
    "K": ["101", "101", "110", "101", "101"],
    "L": ["100", "100", "100", "100", "111"],
    "M": ["101", "111", "111", "101", "101"],
    "N": ["110", "101", "101", "101", "101"],
    "O": ["010", "101", "101", "101", "010"],
    "P": ["110", "101", "110", "100", "100"],
    "Q": ["010", "101", "101", "110", "011"],
    "R": ["110", "101", "110", "101", "101"],
    "S": ["011", "100", "010", "001", "110"],
    "T": ["111", "010", "010", "010", "010"],
    "U": ["101", "101", "101", "101", "111"],
    "V": ["101", "101", "101", "101", "010"],
    "W": ["101", "101", "111", "111", "101"],
    "X": ["101", "101", "010", "101", "101"],
    "Y": ["101", "101", "010", "010", "010"],
    "Z": ["111", "001", "010", "100", "111"],
    "$": ["011", "110", "010", "011", "110"],
    "-": ["000", "000", "111", "000", "000"],
    "+": ["000", "010", "111", "010", "000"],
    "%": ["101", "001", "010", "100", "101"],
    "/": ["001", "001", "010", "100", "100"],
    "#": ["101", "111", "101", "111", "101"],
    "(": ["01", "10", "10", "10", "01"],
    ")": ["10", "01", "01", "01", "10"],
    ".": ["0", "0", "0", "0", "1"],
    ":": ["0", "1", "0", "1", "0"],
    "!": ["1", "1", "1", "0", "1"],
    " ": ["00", "00", "00", "00", "00"],
}

SPRITES = {
    "auctioneer": AUCTIONEER,
    "bidder_body": BODY,
    "chair": CHAIR,
    "paddle": PADDLE,
    "gavel": GAVEL,
    **{f"head_{name}": grid for name, grid in HEADS.items()},
    **{f"arm_{name}": grid for name, (_, grid) in ARM.items()},
}


def text_width(text: str) -> int:
    """Largeur en pixels d'un texte dans la police 3 × 5 (une colonne vide entre les lettres)."""
    glyphs = [FONT.get(c, FONT[" "]) for c in text.upper()]
    return sum(len(g[0]) for g in glyphs) + max(len(glyphs) - 1, 0)


def bundle() -> dict[str, object]:
    """Tout ce que la salle des ventes doit peindre, en JSON."""
    return {
        "palette": PALETTE,
        "outfits": list(OUTFITS),
        "sprites": SPRITES,
        "talk": AUCTIONEER_TALK,
        "blink": AUCTIONEER_BLINK,
        "arm": {name: list(offset) for name, (offset, _) in ARM.items()},
        "heads": list(HEAD_ORDER),
        "chair_top": CHAIR_TOP,
        "plate": list(PLATE),
        "paddle_digits": list(PADDLE_DIGITS),
        "font": FONT,
    }


def _rects(grid: list[str], palette: dict[str, str], dx: int = 0, dy: int = 0) -> list[str]:
    """Un rectangle SVG par suite de pixels de même couleur sur une ligne (SVG plus léger)."""
    shapes = []
    for y, line in enumerate(grid):
        x = 0
        while x < len(line):
            char = line[x]
            end = x
            while end < len(line) and line[end] == char:
                end += 1
            if char != "." and char in palette:
                shapes.append(
                    f'<rect x="{x + dx}" y="{y + dy}" width="{end - x}" height="1"'
                    f' fill="{palette[char]}"/>'
                )
            x = end
    return shapes


def svg(
    layers: list[tuple[list[str], int, int]],
    size: tuple[int, int],
    scale: int,
    label: str,
    css: str = "",
    palette: dict[str, str] | None = None,
) -> str:
    """Image SVG nette (pixels carrés) faite de calques (grille, décalage x, décalage y)."""
    colours = palette or PALETTE
    width, height = size
    shapes = [shape for grid, dx, dy in layers for shape in _rects(grid, colours, dx, dy)]
    return (
        f'<svg class="{escape(css)}" role="img" aria-label="{escape(label)}"'
        f' width="{width * scale}" height="{height * scale}" viewBox="0 0 {width} {height}"'
        f' shape-rendering="crispEdges">{"".join(shapes)}</svg>'
    )


def logo(scale: int = 2) -> str:
    return svg([(GAVEL, 0, 0)], (16, 16), scale, "CoverCast logo", "tr-logo")


def auctioneer(scale: int = 4, arm: str = "raised") -> str:
    """Le commissaire-priseur, marteau levé, pour la une de l'accueil."""
    (dx, dy), grid = ARM[arm]
    top = -min(dy, 0)
    width = max(len(AUCTIONEER[0]), dx + len(grid[0]))
    layers = [(AUCTIONEER, 0, top), (grid, dx, dy + top)]
    return svg(layers, (width, len(AUCTIONEER) + top), scale, "Pixel-art auctioneer", "tr-sprite")


def bidder(index: int = 0, scale: int = 4, raised: bool = True, number: str = "27") -> str:
    """Un enchérisseur vu de dos, panneau levé, pour le jeu."""
    outfit = {**PALETTE, **OUTFITS[index % len(OUTFITS)]}
    head = HEADS[HEAD_ORDER[index % len(HEAD_ORDER)]]
    paddle_top = 0
    top = len(PADDLE) - 2 if raised else 0
    layers = [(head, 0, top), (BODY, 0, top + len(head)), (CHAIR, 0, top + CHAIR_TOP)]
    if raised:
        arm = ["44"] * 9 + ["66"]
        layers += [(PADDLE, 7, paddle_top), ([*reversed(arm)], 13, top + 2)]
        layers += [(_digits(number), 7 + PADDLE_DIGITS[0], paddle_top + PADDLE_DIGITS[1])]
    height = top + CHAIR_TOP + len(CHAIR)
    return svg(layers, (20, height), scale, f"Pixel-art bidder with paddle {number}", "tr-sprite",
               outfit)  # fmt: skip


def paddles(raised: int, total: int = 10, scale: int = 2) -> str:
    """Une rangée de panneaux d'enchère, dont `raised` levés : « 7 chances sur 10 » d'un regard."""
    paddle = svg([(PADDLE, 0, 0)], (len(PADDLE[0]), len(PADDLE)), scale, "", "")
    paddle = paddle.replace(' role="img" aria-label=""', ' aria-hidden="true"')
    return "".join(
        f'<span class="{"tr-up-paddle" if i < raised else "tr-down-paddle"}">{paddle}</span>'
        for i in range(total)
    )


def _digits(text: str, ink: str = "k") -> list[str]:
    """Texte en police 3 × 5, comme une grille (pixels allumés = `ink`)."""
    glyphs = [FONT.get(c, FONT[" "]) for c in text.upper()]
    rows = []
    for y in range(5):
        rows.append(".".join(g[y].replace("1", ink).replace("0", ".") for g in glyphs))
    return rows
