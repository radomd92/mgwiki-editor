"""Build the job's root terminology memo files from one reviewed decision table.

Read-only local generator: writes runs/<job>/vocabulary.json and term-choices.tsv.
Never touches pinned sources, drafts or remote pages.

Usage: python3 scripts/build_algebra_terms.py runs/algebra-20261210
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

DB_SHA = "18a4d18291dcda388b27183b9722e57d57d430f110b784d81b699ff22b307804"
KAJY = "data/vocabulary/kajy-mathematics.sqlite"

# (source_term, source_sense, french_bridge, chosen_expression, origin, source_numbers,
#  english_definition, malagasy_definition, alternatives_rejected, reason)
TERMS = [
    (
        "algebra", "branch of mathematics studying algebraic structures",
        "algèbre", "aljebra", "dictionary", [2],
        "Branch of mathematics that studies algebraic structures and the manipulation of expressions within them.",
        "Sampan' ny matematika mandalina ny rafitra aljebrika sy ny fanodinkodinana ny fanehoana ao anatin' ireo rafitra ireo.",
        ["alzebra loan spelling"], "Kajy exact base entry; live Malagasy article title.",
    ),
    (
        "elementary algebra", "school-level algebra with variables",
        "algèbre élémentaire", "aljebra fototra", "editorial_simple_english", [],
        "The part of algebra taught in schools, using variables for unspecified values and solving equations.",
        "Ny ampahan' ny aljebra ianarana any an-tsekoly, mampiasa voaivo ho an' ny hasarobidy tsy fantatra sy mamaha fampimirana.",
        ["aljebra fanabeazana"], "Descriptive composition; 'fototra' is the local article's word for the elementary level.",
    ),
    (
        "abstract algebra", "algebra of algebraic structures",
        "algèbre abstraite", "aljebra abstrakta", "editorial_simple_english", [],
        "The branch of algebra that studies algebraic structures such as groups, rings and fields in the abstract.",
        "Sampan' ny aljebra mandalina rafitra aljebrika toy ny vory, peratra ary vatana amin' ny fomba tsy mifototra amin' ny ohatra isa.",
        ["aljebra teôrika"], "Transparent loan adjective; no confirmed one-word Malagasy equivalent.",
    ),
    (
        "linear algebra", "algebra of vector spaces and linear maps",
        "algèbre linéaire", "aljebra mizotra", "live_mg_page_langlink", [30],
        "The branch of algebra studying vector spaces, matrices and linear transformations.",
        "Sampan' ny aljebra mandalina ny habaka vektera, ny vohoka ary ny fanovana mizotra.",
        ["aljebra mirazoitra"], "Live Malagasy page title from en->mg langlink evidence.",
    ),
    (
        "arithmetic", "elementary number operations",
        "arithmétique", "aritmetika", "live_mg_page_langlink", [],
        "The branch of mathematics dealing with numbers and basic operations on them.",
        "Sampan' ny matematika miady amin' ny isa sy ny asa fototra atao aminy.",
        ["kajy isa"], "Live Malagasy page title and existing local article usage.",
    ),
    (
        "algebraic structure", "set with operations",
        "structure algébrique", "rafitra aljebrika", "existing_local_article", [4],
        "A set together with one or more operations defined on it and the laws they obey.",
        "Vondrona iray miaraka amin' ny asa iray na maromaro voafaritra aminy sy ny lalàna arahiny.",
        ["rafitra matematika"], "Existing Malagasy article wording; Kajy has 'structure'.",
    ),
    (
        "algebraic operation", "operation on a set",
        "opération algébrique", "asa aljebrika", "editorial_simple_english", [],
        "A rule that combines elements of a set to produce another element of that set.",
        "Fitsipika mampiaraka singa ao amin' ny vondrona iray ka mamoaka singa hafa ao amin' io vondrona io.",
        ["fikajiana aljebrika"], "No dictionary entry for 'opération'; 'asa' is the plain Malagasy noun for an operation.",
    ),
    (
        "expression (mathematics)", "mathematical expression",
        "expression", "fanehoana", "editorial_simple_english", [],
        "A finite combination of symbols that is well formed according to the rules of the context.",
        "Fitambarana voafetra ny marika izay mifanaraka amin' ny fitsipiky ny sehatra misy azy.",
        ["fehezanteny"], "Descriptive noun; glossed once with the English/French term.",
    ),
    (
        "variable", "symbol for an unspecified value",
        "variable", "voaivo", "dictionary", [86],
        "A symbol standing for a value that is not fixed or not yet known.",
        "Marika misolo hasarobidy tsy voafaritra na tsy mbola fantatra.",
        ["mpanova", "mpisolotoerana"], "Kajy exact entry; existing local article used an unclear phrase.",
    ),
    (
        "polynomial", "sum of terms with non-negative integer powers",
        "polynôme", "maromiantaona", "dictionary", [101],
        "An expression made of terms added or subtracted, each a constant or a product of constants and variables with non-negative integer powers.",
        "Fanehoana misy ampahany ampiana na esorina, ka isa tsy miova na vokatry ny fampitomboana isa tsy miova sy voaivo amin' ny toraka isa feno tsy miiba ny tsirairay.",
        ["maromiantoana"], "Kajy exact spelling; normalizes the existing article variant 'maromiantoana'.",
    ),
    (
        "monomial", "one-term polynomial",
        "monôme", "tokamiantaona", "dictionary", [99],
        "A polynomial with a single term.",
        "Maromiantaona manana ampahany tokana.",
        [], "Kajy exact entry.",
    ),
    (
        "binomial", "two-term polynomial",
        "binôme", "roamiantaona", "dictionary", [98],
        "A polynomial with two terms.",
        "Maromiantaona manana ampahany roa.",
        [], "Kajy exact entry.",
    ),
    (
        "trinomial", "three-term polynomial",
        "trinôme", "telomiantaona", "derived_glossary_pattern", [98, 99],
        "A polynomial with three terms.",
        "Maromiantaona manana ampahany telo.",
        [], "Derived from the Kajy toka-/roa- prefix pattern for -nomial; recorded as derived, not attested.",
    ),
    (
        "degree (of a polynomial)", "maximal exponent sum",
        "degré", "ambaratonga", "dictionary", [5],
        "The largest sum of variable exponents among the terms of a polynomial.",
        "Isan' ny toraka lehibe indrindra amin' ny voaivo ao amin' ny ampahany iray, raha jerena ny ampahany rehetra.",
        ["haavo"], "Kajy exact entry for 'degré'.",
    ),
    (
        "coefficient", "constant factor of a term",
        "coefficient", "fatra", "dictionary", [96],
        "The constant factor multiplying the variables of a term.",
        "Isa tsy miova ampitomboina amin' ny voaivo ao amin' ny ampahany iray.",
        ["koeifisienta"], "Kajy exact entry; glossed once because the general-language sense differs.",
    ),
    (
        "matrix", "rectangular array of numbers",
        "matrice", "vohoka", "dictionary", [97],
        "A rectangular array of numbers or expressions arranged in rows and columns.",
        "Fandaminana mahitsizoro ny isa na fanehoana, milahatra sy mitsangana.",
        ["matrisy"], "Kajy exact entry.",
    ),
    (
        "vector", "element of a vector space",
        "vecteur", "vektera", "dictionary", [100],
        "An element of a vector space, often drawn as an arrow with length and direction.",
        "Singa ao amin' ny habaka vektera, matetika aseho amin' ny tsipika manana halava sy fitodika.",
        ["tsilo", "tandra"], "Kajy lists three candidates; 'vektera' is the transparent loan matching international usage.",
    ),
    (
        "vector space", "module over a field",
        "espace vectoriel", "habaka vektera", "editorial_simple_english", [],
        "A set of vectors with addition and scalar multiplication obeying the usual laws.",
        "Vondrona vektera manana fifanampiana sy fifampitomboana amin' ny isa, manaraka ny lalàna mahazatra.",
        ["espace vektoriela"], "Descriptive composition; no Kajy entry for the compound.",
    ),
    (
        "group", "set with associative operation, identity and inverses",
        "groupe", "vory", "dictionary", [94],
        "A set with an associative operation, an identity element and an inverse for every element.",
        "Vondrona manana asa mampiombona, singa moana ary fotitra ho an' ny singa tsirairay.",
        [], "Kajy exact entry; live Malagasy page 'Vory (matematika)'.",
    ),
    (
        "ring", "set with two operations",
        "anneau", "peratra", "dictionary", [95],
        "A set with addition and multiplication where addition forms a group and multiplication is associative and distributes over addition.",
        "Vondrona manana fifanampiana sy fifampitomboana, ka ny fifanampiana mamorona vory ary ny fifampitomboana mampiombona sy mampiparitaka amin' ny fifanampiana.",
        [], "Kajy exact entry.",
    ),
    (
        "field", "commutative ring where nonzero elements are invertible",
        "corps", "vatana", "dictionary", [103],
        "A commutative ring in which every nonzero element has a multiplicative inverse.",
        "Peratra manohi-pamadihana izay manana fotitra fampitomboana ny singa tsy aotra rehetra.",
        ["kora"], "Kajy exact entry; glossed once because the general-language sense is 'body'.",
    ),
    (
        "abelian group", "commutative group",
        "groupe abélien", "vory abeliana", "dictionary", [94],
        "A group whose operation is commutative.",
        "Vory manohi-pamadihana ny asany.",
        [], "Kajy 'Abeliana' plus 'vory'.",
    ),
    (
        "axiom", "assumed starting statement",
        "axiome", "matoan-kevitra", "live_mg_page_langlink", [16],
        "A statement accepted as a starting point without proof.",
        "Fehezankevitra ekena ho fiandohana tsy misy porofo.",
        ["ankina"], "Live Malagasy page title used by the en->mg langlink; Kajy has 'ankina' as a variant.",
    ),
    (
        "theorem", "proved statement",
        "théorème", "teôrema", "editorial_simple_english", [],
        "A statement that has been proved from axioms and earlier results.",
        "Fehezankevitra efa voaporofo avy amin' ny matoan-kevitra sy ny vokatra teo aloha.",
        ["fehezankevitra voaporofo"], "Established loan in Malagasy mathematical writing; no Kajy entry.",
    ),
    (
        "function", "map between sets",
        "fonction", "lefa", "live_mg_page_langlink", [90],
        "A rule that assigns exactly one output value to each input value.",
        "Fitsipika manome vokatra tokana ho an' ny singa fampidirana tsirairay.",
        [], "Live Malagasy page title 'Lefa'; Kajy exact entry.",
    ),
    (
        "set", "collection of objects",
        "ensemble", "vondrona", "dictionary", [485],
        "A collection of distinct objects considered as a whole.",
        "Fitambarana zavatra samihafa heverina ho iray manontolo.",
        [], "Kajy exact entry; live Malagasy page via set-theory langlink.",
    ),
    (
        "integer", "whole number",
        "entier", "isa tsimivaky", "live_mg_page_langlink", [100],
        "A whole number, positive, negative or zero.",
        "Isa feno, na miabo, na miiba, na aotra.",
        ["isa feno"], "Live Malagasy page title 'Isa tsimivaky'.",
    ),
    (
        "natural number", "counting number",
        "entier naturel", "isa nanahary", "live_mg_page_langlink", [],
        "A counting number 0, 1, 2, 3 and so on.",
        "Isa fanisana 0, 1, 2, 3 sy ny manaraka.",
        [], "Live Malagasy page title 'Isa nanahary'.",
    ),
    (
        "rational number", "ratio of integers",
        "nombre rationnel", "isa voasaina", "live_mg_page_langlink", [],
        "A number expressible as a ratio of two integers.",
        "Isa azo aseho amin' ny endrika fizarana isa tsimivaky roa.",
        [], "Live Malagasy page title; existing local article usage.",
    ),
    (
        "real number", "number on the continuous line",
        "nombre réel", "isa voatsapa", "live_mg_page_langlink", [],
        "A number that can be written as a possibly infinite decimal, representing a point on the number line.",
        "Isa azo soratana amin' ny endrika desimala mety tsy manam-petra, misolo teboka iray amin' ny tsipika isa.",
        [], "Live Malagasy page title; existing local article usage.",
    ),
    (
        "complex number", "number with real and imaginary parts",
        "nombre complexe", "isa haro", "live_mg_page_langlink", [],
        "A number of the form a + bi where a and b are real and i squared is minus one.",
        "Isa amin' ny endrika a + bi, ka isa voatsapa ny a sy b ary ny i toradroa dia miiba iray.",
        [], "Live Malagasy page title; existing local article usage.",
    ),
    (
        "addition", "sum operation",
        "addition", "fifanampiana", "dictionary", [919],
        "The operation of combining two quantities into a sum.",
        "Asa mampiaraka habe roa ka mamoaka tendro.",
        [], "Kajy exact entry.",
    ),
    (
        "multiplication", "product operation",
        "multiplication", "fifampitomboana", "dictionary", [920],
        "The operation of repeated addition, or the product of two quantities.",
        "Asa mamerina ny fifanampiana, na vokatry ny fampitomboana habe roa.",
        [], "Kajy exact entry.",
    ),
    (
        "subtraction", "difference operation",
        "soustraction", "fanalana", "editorial_simple_english", [],
        "The operation of taking one quantity away from another.",
        "Asa manala habe iray amin' ny habe hafa.",
        [], "No Kajy entry; 'manala' is the plain Malagasy verb.",
    ),
    (
        "division", "quotient operation",
        "division", "fizarana", "dictionary", [921],
        "The operation that splits a quantity into equal parts, the inverse of multiplication.",
        "Asa mizara habe ho ampahany mitovy, mifanohitra amin' ny fifampitomboana.",
        [], "Kajy exact entry.",
    ),
    (
        "exponentiation (power)", "repeated multiplication",
        "puissance", "toraka", "dictionary", [93],
        "The operation of raising a number to a power, repeated multiplication of a factor.",
        "Asa mampiakatra isa amin' ny toraka, dia fampitomboana miverimberina ny iray amin' ny anton-javatra.",
        [], "Kajy exact entry; live Malagasy page 'Toraka (matematika)'.",
    ),
    (
        "root", "inverse of a power",
        "racine", "faka", "dictionary", [67],
        "A value that, raised to a given power, gives a specified number.",
        "Hasarobidy izay, raha akarina amin' ny toraka iray, dia manome isa voafaritra.",
        [], "Kajy exact entry 'Faka'.",
    ),
    (
        "identity element (neutral)", "neutral element",
        "élément neutre", "singa moana", "dictionary", [11],
        "An element that leaves every element unchanged under the operation.",
        "Singa tsy manova singa hafa rehefa ampiharina aminy ny asa.",
        [], "Kajy 'Moana' for neutre.",
    ),
    (
        "inverse element", "opposite or reciprocal element",
        "élément inverse", "singa fotitra", "dictionary", [12],
        "An element that combines with a given element to give the identity.",
        "Singa mampiaraka amin' ny singa iray ka mamoaka ny singa moana.",
        [], "Kajy 'Fotitra' for inverse.",
    ),
    (
        "commutative", "order-independent law",
        "commutatif", "manohi-pamadihana", "dictionary", [13],
        "A law stating that swapping the operands does not change the result.",
        "Lalàna milaza fa tsy miova ny vokatra raha mifamadika ny singa ampiharina.",
        ["mifamadika", "komotativa"], "Kajy description; used for the law and its adjective form.",
    ),
    (
        "associative", "grouping-independent law",
        "associatif", "mampiombona", "dictionary", [14],
        "A law stating that regrouping operands does not change the result.",
        "Lalàna milaza fa tsy miova ny vokatra raha ovaina ny fikambanan' ny singa.",
        [], "Kajy exact entry.",
    ),
    (
        "distributive", "distribution over addition",
        "distributif", "mampiparitaka", "dictionary", [15],
        "A law stating that multiplication distributes over addition.",
        "Lalàna milaza fa miparitaka amin' ny fifanampiana ny fifampitomboana.",
        [], "Kajy exact entry.",
    ),
    (
        "isomorphism", "structure-preserving bijection",
        "isomorphisme", "tovirafitra", "dictionary", [17],
        "A bijection that preserves the operations and structure of two algebraic objects.",
        "Fifanarahana roa sosona mitahiry ny asa sy ny rafitry ny zavatra aljebrika roa.",
        [], "Kajy entry 'Tovirafitra'.",
    ),
    (
        "ideal", "ring subset closed under multiplication",
        "idéal", "idealy", "dictionary", [18],
        "A subset of a ring closed under addition and under multiplication by any ring element.",
        "Zana-vondron' ny peratra mihidy amin' ny fifanampiana sy amin' ny fampitomboana amin' ny singa rehetra ao amin' ny peratra.",
        [], "Kajy loan entry.",
    ),
    (
        "lattice", "partially ordered set with joins and meets",
        "treillis", "harato", "dictionary", [19],
        "A partially ordered set in which every two elements have a least upper bound and a greatest lower bound.",
        "Vondrona misy filaharana ampahany ka manana fetra ambony kely indrindra sy fetra ambany lehibe indrindra ny singa roa rehetra.",
        [], "Kajy exact entry.",
    ),
    (
        "category (mathematics)", "objects and morphisms",
        "catégorie", "sokajy", "dictionary", [20],
        "A collection of objects and structure-preserving arrows between them, with composition.",
        "Fitambaran-javatra sy zana-tsipika mitahiry rafitra eo anelanelany, miaraka amin' ny fifanampiana azy.",
        [], "Kajy exact entry; the wiki 'Sokajy' namespace is unrelated.",
    ),
    (
        "functor", "map between categories",
        "foncteur", "mpandefa", "dictionary", [21],
        "A structure-preserving map from one category to another.",
        "Fandefasana mitahiry rafitra avy amin' ny sokajy iray ho any amin' ny sokajy hafa.",
        [], "Kajy exact entry.",
    ),
    (
        "logarithm", "inverse of exponentiation",
        "logarithme", "logaritima", "dictionary", [22],
        "The exponent to which a base must be raised to produce a given number.",
        "Ny toraka izay ateraka ny fototra iray mba hamoahana isa voafaritra.",
        ["anaiso"], "Kajy entries 'Anaiso' and 'Logaritima'; the loan is clearer.",
    ),
    (
        "geometry", "study of shapes and space",
        "géométrie", "jeômetria", "live_mg_page_langlink", [],
        "The branch of mathematics studying shapes, sizes, positions and properties of space.",
        "Sampan' ny matematika mandalina ny endrika, ny habe, ny toerana ary ny toetran' ny habaka.",
        ["rikitra", "fifanandrifiana"], "Live Malagasy page title and existing local article usage.",
    ),
    (
        "topology", "study of continuous deformation",
        "topologie", "tôpôlôjia", "existing_local_article", [],
        "The branch of mathematics studying properties preserved under continuous deformation.",
        "Sampan' ny matematika mandalina ny toetra mitoetra rehefa ovaina mitohy ny endrika.",
        ["anatoerana"], "Existing local article usage.",
    ),
    (
        "analysis (mathematics)", "study of limits and continuity",
        "analyse", "fanadihadiana", "dictionary", [9],
        "The branch of mathematics studying limits, continuity, derivatives and integrals.",
        "Sampan' ny matematika mandalina ny fetra, ny fitohizana, ny dérivée ary ny intégrale.",
        [], "Kajy exact entry; existing local article usage.",
    ),
    (
        "logic", "study of valid reasoning",
        "logique", "lôjika", "live_mg_page_langlink", [],
        "The study of valid reasoning and formal inference.",
        "Fandalinana ny fisainana marina sy ny fanatsoahana ara-dalàna.",
        [], "Live Malagasy page title.",
    ),
    (
        "number theory", "study of integers",
        "théorie des nombres", "teôrian' ny isa", "existing_local_article", [],
        "The branch of mathematics studying the properties of integers.",
        "Sampan' ny matematika mandalina ny toetran' ny isa tsimivaky.",
        [], "Existing local article usage.",
    ),
    (
        "combinatorics", "study of counting and arrangement",
        "combinatoire", "fangaro", "existing_local_article", [],
        "The branch of mathematics studying counting, arrangement and combination of objects.",
        "Sampan' ny matematika mandalina ny fanisana, ny fandaminana ary ny fampifangaroana zavatra.",
        [], "Existing local article usage 'fangaro (combinaison)'.",
    ),
]


def main(job: Path) -> int:
    records = []
    rows = ["source_term\tfrench_bridge\tchosen_expression\torigin\tsource_numbers"]
    for (
        term, sense, french, mg, origin, numbers, en_def, mg_def, rejected, reason
    ) in TERMS:
        record = {
            "source_language": "en",
            "source_term": term,
            "source_sense": sense,
            "domain": "algebra",
            "chosen_expression": mg,
            "english_definition": en_def,
            "malagasy_definition": mg_def,
            "definition_origin": origin,
            "status": "selected" if origin == "dictionary" else "provisional",
            "french_bridge": french,
            "alternatives_rejected": rejected,
            "reason": reason,
            "evidence_files": ["term-style-decisions.md"],
        }
        if numbers:
            record["selected_source_numbers"] = numbers
            record["database_sha256"] = DB_SHA
            record["evidence_files"].append(KAJY)
        records.append(record)
        rows.append(
            f"{term}\t{french}\t{mg}\t{origin}\t"
            + (",".join(str(n) for n in numbers) if numbers else "")
        )
    (job / "vocabulary.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (job / "term-choices.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"wrote {len(records)} vocabulary records")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
