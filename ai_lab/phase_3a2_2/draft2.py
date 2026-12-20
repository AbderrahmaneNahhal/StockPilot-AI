"""Build the separate review draft. Never read or write draft-1."""

import json
from hashlib import sha256
from pathlib import Path
from unicodedata import normalize

from draft import allocation
from draft2_editorial import HEADINGS, PRODUCTS, RULES
from draft2_sections import ARTICLES, NOTICES_AR

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "ai_lab/datasets/synthetic/phase-3a22-draft-2"
REGISTERS = ("fr", "ar", "darija-latn", "mix")
STARTS = {
    "fr": "Pour un retour de convenance, le délai est de {days} jours calendaires à compter de la remise.",
    "ar": "مدة الإرجاع الاختياري {days} يوما تقويميا من تاريخ التسلم.",
    "darija-latn": "Men nhar li tsellmti fih lproduit, 3ndek {days} youm bach tlb retour 3adi. Kat7seb 7ta nhar l3otla.",
    "mix": "Retour de convenance : {days} jours calendaires à partir de nhar taslim.",
}
ORDER = {
    "cahiers": (0, 3, 1, 2, 5, 4),
    "ramettes": (2, 0, 1, 3, 5, 4),
    "blocs-notes": (3, 1, 2, 0, 4, 5),
    "stylos": (2, 1, 4, 0, 3, 5),
    "crayons": (3, 2, 0, 4, 1, 5),
    "marqueurs": (1, 2, 5, 0, 3, 4),
    "classeurs": (0, 2, 5, 1, 3, 4),
    "chemises": (0, 1, 2, 3, 4, 5),
    "agrafes": (1, 3, 2, 0, 4, 5),
}

FAQS = {
    "cahiers": ("Film t7yed, wach dftar howa lli f ticket ?", "Regarde format, réglure et pages. Deux cahiers de la même couleur peuvent avoir des références différentes."),
    "ramettes": ("Chno kayferre9 carton dyal transport w ramette ?", "Le carton regroupe l’envoi. Les bandes des enveloppes intérieures identifient les ramettes. Jib référence commande m3a l’étiquette."),
    "blocs-notes": ("Bloc imprimé à la demande, wach kayban f bon ?", "Qelleb 3la mention de la finition sur la ligne de retrait. Une couverture standard peut ressembler à celle d’un bloc personnalisé."),
    "stylos": ("Stylo bleu lli f tswira, stylo wa7ed wla pack ?", "La ligne d’achat permet de distinguer l’unité et le sachet. Qaren aussi la pointe et l’encre, puis vérifie le conditionnement au métier."),
    "crayons": ("HB kaykfi bach n3ref lboita ?", "La dureté peut être commune à plusieurs paquets. Chouf forme, gomme et référence sur la bande avant d’orienter le dossier."),
    "marqueurs": ("Borne wla web, kifach n3ref ?", "La trace d’achat indique le circuit. Qaren la palette complète et le type de pointe avec la ligne enregistrée."),
    "classeurs": ("Format A4 ou largeur de dos, chno n9iss ?", "Les deux comptent pour distinguer la variante. Un classeur A4 fin et un A4 large n’ont pas la même référence."),
    "chemises": ("Chemise wa7da, wach mn lot lli f reçu ?", "Regarde d’abord la bande et les rabats. Khlli les chemises de lots différents séparées pendant le comptage."),
    "agrafes": ("Ma kaybanch calibre f tswira, chno ndir ?", "Propose une photo de l’étiquette de côté et du ticket. La même couleur d’emballage ne suffit pas à identifier le calibre."),
}

LOCAL_CASES = {
    "cahiers": ("darija-latn", "Dftar f sac m3a khouh", (
        "Wa7ed ja b juj dafatir kaychbho lb3diyathom. Wa7ed mtrbe3, lakhor msettar. Loun dyal couverture b7al b7al, w f tswira ma kayban ghir loun. Qbel ma tjawb, sewwlo 3la réglure w 3edd dyal sfay7, w chof wach ticket fih nafs dftar lli bgha yrje3.",
        "Ila howa 7yed plastique ghir bach ychof sfay7, hadchi bo7do ma kay7kmch 3la dftar. Khass tchof wach sfay7 kamlin w byadin. Ma tjerrb la stylo la crayon 3lih bach tchof wach lwer9 mzyan. Ila kayna chi wer9a mktouba wla m7yda, chof l'exception.",
        "Mra kayjib dftar w kaygol lik kan na9es wer9a mn nhar khdah. Sjejel had lhadra w ref lli f ticket, w ferre9ha 3la wa7ed 7yed wer9a mn b3d. Lwel kaymchi l contrôle dyal ssna3a. Tani kayrje3 l9a3ida dyal retour 3adi, bla ma nbdlo l'ajel wla lguichet.",
    )),
    "crayons": ("ar", "فحص الحزمة التي تشبه حزمة أخرى", (
        "قد تحمل حزمتان درجة الصلابة نفسها وتختلفان في شكل جسم القلم أو وجود الممحاة. يقرأ الموظف سطر الشراء واسم الحزمة على الشريط، ثم يطابق الخصائص الظاهرة. إذا تعذر التمييز يطلب وصف الشكل ولا يفتح الحزمة للوصول إلى قلم بعينه.",
        "يلاحظ الموظف إن كان شريط الإغلاق في مكانه، وما إذا كان المنتج المعروض هو الحزمة التي يصفها الإيصال. إعادة وضع شريط منفصل لا تعيد حالة الإغلاق الأصلية. يظل وصف القطع المفصولة مفيدا لتحديد المنتج ولكنه لا يلغي الاستثناء المتعلق بفتح الشريط.",
        "إذا أشار المشتري إلى قلم مكسور يمكن رؤيته وراء الشريط، يسجل الموظف موضع الكسر دون إخراج القلم أو اختبار بقية الأقلام. هذا ملف عيب، ولا يلزم منه أن حزمة مفتوحة أو ناقصة أصبحت مؤهلة للإرجاع الاختياري. تبقى ملاحظات الحالتين مستقلة في السجل.",
        "مثال على اختلاف السطر: تظهر في الصورة علبة مثلثة الأقلام، بينما يصف الإيصال حزمة أقلام سداسية. يبقى التحقق معلقا حتى يتضح أي علبة سلمت للمشتري. إذا وصلت صورة أخرى لكيس مختلف فلا تضاف محتويات الكيس إلى العدد الأول، بل يفحص كل منتج برقم سطره وحالة شريطه.",
        "قبل حفظ الطلب يدوّن الموظف مكان الشباك الذي أصدر الإثبات وتاريخ تسلم الحزمة. وقت إرسال الصورة لا يغير ذلك التاريخ. ويوضح السجل إن كانت المشكلة عدم مطابقة المرجع أو نزع الشريط أو وجود كسر ظاهر، لأن المعلومات المطلوبة لحل كل واحدة من الحالات تختلف.",
    )),
    "chemises": ("mix", "Comptage f point d’enlèvement", (
        "Au comptoir, ddir chaque lot f blassa bo7do. Une chemise rouge à rabats n’est pas forcément la même taille que celle juste à côté. Le comptage sert d’abord à faire le lien entre la bande, le format et la référence du reçu.",
        "Une bande t7ellat n’empêche pas à elle seule le contrôle. Il faut retrouver toutes les chemises de ce lot avec la bande. Si des pièces sont venues d’un autre sac, écrire ce fait sur la liste de comptage avant de parler d’un retour accepté.",
        "Une couture ouverte constatée à réception peut faire l’objet d’un constat différent. Identifier dik chemise bo7dha au lieu de la remplacer par une chemise d’un autre lot. Le Business Service confirme les unités de vente ; la liste du comptoir décrit les éléments présentés.",
        "Un exemple de confusion : la bande indique des chemises à rabats, mais il reste une chemise à élastique entre les autres. Khlli had l’écart f la liste, même si l’agent arrive au nombre attendu. Le contrôle de composition se fait avant de considérer le dossier comme complet.",
        "Si deux lots sont déposés ensemble, noter une ligne de comptage par bande et par reçu. Matqsemch au hasard les chemises qui n’ont plus de repère. Demander quelle ligne est concernée permet de choisir le bon traitement et de garder l’observation de défaut dans son propre dossier.",
    )),
    "classeurs": ("ar", "التمييز بين تجربة الحلقات وحالة الاستعمال", (
        "ابدأ بتحديد قياس المصنف وعرض ظهره والرقم الظاهر في الإيصال. قد يكون الغلاف من اللون نفسه في مصنفين مختلفي السعة. لا تستبدل مرجع المصنف بعبارة عامة مثل الصنف الأزرق إذا تعذر قراءة القياس المكتوب.",
        "في المصنف العادي يمكن رفع الحماية وتحريك الحلقات وهي فارغة. لا يحتاج هذا الفحص إلى إدخال ورقة أو الضغط على الحلقة. إذا كانت هناك بطاقة مخصصة ملصقة أو ثقوب تدل على الاستعمال، توصف هذه العلامات عند تطبيق الاستثناء.",
        "في طلب الهاتف يسجل الاتفاق قبل الإحضار؛ الشراء من الشباك يعود إلى شباكه. إذا تبين عند التسلم أن الحلقة منحرفة، يوصف الانحراف قبل تحريكها مرة أخرى. هذا الفحص يتبع ملف العيب ولا يحل محل مراجعة شروط الإرجاع الاختياري.",
        "قد يعرض المشتري إيصال مصنف عريض ويحضر مصنفا أضيق من فئة الحجم نفسها. يطلب الموظف السطر الموافق ولا يستعين بكتيب المقاسات لتصحيح الإيصال من تلقاء نفسه. تحدد هذه الخطوة المنتج محل الطلب قبل تقدير الحالة أو تطبيق أي استثناء متعلق بالاستعمال.",
        "إذا انفصلت الحماية وحدها، يسجل الاختبار الفارغ كما وقع. وإذا وجدت في الداخل بطاقة اسم ملصقة أو علامة ثقب، يوصف موضعها حتى يميز المراجع بين أثر التخصيص وسوء محاذاة الحلقة. يمكن للملف بعد ذلك توجيه فحص العيب دون الخلط بين الاثنين.",
    )),
    "stylos": ("darija-latn", "Pack kamel wla stylo bo7do", (
        "Ila jab lik stylo bo7do w f commande kayban pack, matbda ta7kem 3la wa7ed menhom 7ta t3ref chno tba3. Chof lon dyal l7ber w no3 dyal pointe, w sewwel wach lbqiya dyal sachets m3ahom. Confirmation dyal taslim katkml had sster, ma kat3wdoch.",
        "Carton kbir y9der ykoun t7ell bach yqelleb 3la commande, hadi ma katsawich sachet m7ellol. Ila f sachet dyal pack na9es stylo, ma tzidch wa7ed kayshbeh lih mn boita khra. Sjejel chno l9iti w chof l'exception dyal pack.",
        "Ila wa7ed stylo kayserreb, sjejel ref dyalo w no3 l7ber f dossier l3ib. Momkin ychofou ghir had stylo. Had l'examen ma kay3tich droit bach trje3 pack t7ell. Ila commande jat mn b3id, khalli accord dyal dépôt mrebout b nafs dossier dyal commande.",
    )),
    "agrafes": ("mix", "Calibre lli f ticket", (
        "Avant d’ouvrir quoi que ce soit, qra le calibre sur le côté de la boîte. Deux boîtes avec la même couleur peuvent contenir des bandes de longueurs différentes. La notice d’une agrafeuse sert à parler de compatibilité mécanique, pas à choisir le calibre qui figure sur le ticket.",
        "Si le seul document est un mail sans ligne de vente, khalli le dossier en attente de la preuve. Pour une boîte scellée, regarde l’étiquette et la fermeture. Ne fais pas passer une bande d’un emballage à l’autre pour combler une différence apparente de calibre.",
        "Des bandes m3ewjin visibles sous une fermeture intacte partent en constat de défaut. Une boîte qui a déjà servi à mélanger des calibres relève de l’exception de convenance. Confirmer l’identification avec le métier avant de renseigner les unités.",
        "Une boîte avec bandes longues peut porter le même calibre qu’une version à bandes courtes. Qaren le calibre et la longueur sur l’étiquette, sans te fier au nombre apparent de bandes. Si la référence ne colle pas au ticket, demander la bonne ligne plutôt que conclure sur la seule ressemblance.",
        "Pour documenter une déformation, chof si elle se voit de l’extérieur et décris la fermeture. Une fois les bandes transférées dans une autre boîte, une photo ne permet plus de les rattacher au conditionnement initial. Garder les deux observations aide à orienter le dossier sans confondre l’état et l’identité.",
    )),
    "ramettes": ("ar", "متابعة ظرف الرزمة من الشحن إلى التسليم", (
        "قد تصل رزم الورق داخل كرتون واحد مع طلبية تجمع مقاسات وأوزانا مختلفة. تحفظ مطابقة سطر الطلب وأثر التسليم قبل النظر في حالة الغلاف. لا يمكن أن يكون غلاف رزمة أخرى دليلا على حالة الرزمة التي قدمت فعليا للفحص.",
        "يفصل الموظف بين كرتون الشحن وبين الأظرفة الداخلية. فتح الكرتون من أجل التعرف على الطلب لا يحمل معنى فتح ظرف الرزمة. إذا كانت الأظرفة سليمة يفحص الملف مع شروط المسار العادي؛ وإذا وجد ظرف داخلي مفتوح يراجع الاستثناء المذكور في آخر السياسة.",
        "عند وجود تمزق يطلب سجل الملاحظة عند التسليم وإثبات الطلب. لا يعاد لصق الظرف أو ضغط الكرتون لإعادة بناء الحالة. إذا لم يتضح أن الضرر حصل أثناء التسليم يطلب توضيحا بدلا من اتخاذ القرار اعتمادا على صورة للكرتون بعد وصوله.",
        "في الطلب الذي يسلم على دفعات، يطابق الموظف الظرف المتضرر بالطرد الوارد في سجل التسليم المقابل. وصول طرد آخر لاحقا لا يغير تاريخ تسلم الرزمة الأولى. وإذا جمعت الرزم بعد الاستلام، تبقى بيانات كل سجل مرتبطة بالأصناف التي شملها.",
        "يمكن توضيح موضع التمزق بصورة تظهر حافة الظرف وعلامة الرزمة دون نقل الورق. إذا كانت القطعة البيضاء تشبه قطعة من طلب آخر، يطلب مرجع السطر وطريقة التسليم معا. الغرض من هذا الوصف ضبط هوية القطعة وتوقيت الملاحظة، لا افتراض سبب الضرر.",
    )),
    "marqueurs": ("darija-latn", "Coffret dyal borne w coffre dyal web", (
        "Wa7ed y9der yjib ticket dyal borne w mail dyal commande web f nafs nhar. Ma tkhllathomch : sewwlo chno howa lcoffret lli m3ah w qra palette lli f justificatif dyalo. Lbornat ma katkhddemch b nafs tari9a dyal web ila bghiti tdeposer talab.",
        "F lcoffret, qaren lwan w bouchons m3a lista lli 3la l'emballage. Ila l bouchon wa7ed na9es wla tbddl chi lon, sejjlha b wadou7. Ma t9issch lon dyal bouchon bo7do bach t9oul chno no3 dyal pointe, 7it marqueurs dyal tableau w dyal lwer9 y9dro ychbho.",
        "Ila t7ellat lboita bach ybda ykteb w lmarqueur ma 3tach trait, y9der ysjejel l3ib mn dik sa3a. Qyed lon w pointe, w matjerrbch ga3 lmarqueurs lokhrin. Dossier dyal l3ib wa7do, w retour 3adi 3ndo chourout dyalo f had lwar9a.",
    )),
    "blocs-notes": ("mix", "Inscription w moment du retrait", (
        "Avant de feuilleter, regarde le dessus du bloc : le même papier peut servir à un bloc standard et à une version marquée au moment du retrait. Si le justificatif donne un autre format, sewwel sur le bloc réellement présenté.",
        "Pour un bloc standard, les feuilles doivent rester présentes et vierges. Ma tqetta3 7ta wer9a pour voir si le collage tient. Une reliure déjà décollée à la remise se décrit dans le dossier de défaut.",
        "Un film ba9i msdoud ne rend pas un bloc personnalisé éligible au retour de convenance. La demande passe par le point de retrait, même si la réservation a été faite ailleurs. Les dates de réservation et de remise restent deux repères différents.",
        "Ila jabo juj blocs f nafs sac, rapproche chaque dessus et chaque finition de la ligne qui lui correspond. Un bloc encollé peut ressembler à un bloc à spirale sur une photo prise de face. Demande un cliché du dos et vérifie le bon de retrait avant d’examiner l’état.",
        "Une inscription livrée dans le cadre de la personnalisation n’est pas un simple repère de couleur. Kteb chno kayban sur le dessus et la mention figurant au retrait, sans ouvrir un emballage resté intact. Si le problème concerne la reliure à la remise, consigne cette observation dans le dossier approprié.",
    )),
}


def segment(key, title, value):
    return f"## {key} | {title}\n\n{value.strip()}\n\n"


def table(lines):
    title, *rows = lines
    return "\n".join("| " + " | ".join(row) + " |" for row in (title, ("---",) * len(title), *rows))


def letter(n):
    return chr(ord("A") + n)


def policy(family, lang, days=None, condensed=False):
    register = REGISTERS.index(lang)
    duration, proof, canal, condition, exception, defect = RULES[family]
    names = HEADINGS[lang]
    start = STARTS[lang].format(days=duration if days is None else days)
    controls = (
        ("regle", names[0], start),
        ("preuve", names[1], proof[register]),
        ("canal", names[2], canal[register]),
        ("etat", names[3], condition[register]),
        ("exception", names[4], exception[register]),
        ("defaut", names[5], defect[register]),
    )
    if condensed:
        return "".join(segment(*controls[index]) for index in ORDER[family])
    order = ["regle"] + [controls[index][0] for index in ORDER[family] if index not in {0, 4, 5}]
    by_key = {item[0]: item for item in controls}
    core = [segment(*by_key[key]) for key in order]
    if lang == "fr":
        details = ARTICLES[family]
        for index, (title, text) in enumerate(details[:-1], 2):
            core.append(segment(f"article-{index}", f"Article {index} · {title}", text))
        if family in {"ramettes", "stylos", "chemises"}:
            core.append(segment("grille", "Orientation du constat", table((
                ("Origine du dossier", "Première vérification"),
                ("Convenance", condition[0]),
                ("Écart d’identification", proof[0]),
                ("Défaut à la remise", defect[0]),
            ))))
        core.append(segment("annexe", f"Annexe · {details[-1][0]}", details[-1][1]))
        core.append(segment("renvoi", "Renvoi vers l’exception", f"Lire l’exception avec le délai et l’état. "
                            f"Le contrôle porte sur la référence exacte des {PRODUCTS[family][0]} présentés. "
                            "Une indication de notice ou de FAQ ne remplace pas la décision fondée sur ces articles."))
    elif family in LOCAL_CASES and LOCAL_CASES[family][0] == lang:
        _, title, paragraphs = LOCAL_CASES[family]
        core.append(segment("cas-pratique", title, "\n\n".join(paragraphs)))
    if family in {"stylos", "marqueurs", "ramettes"}:
        core.extend(segment(*by_key[key]) for key in ("defaut", "exception"))
    else:
        core.extend(segment(*by_key[key]) for key in ("exception", "defaut"))
    return "".join(core)


def generate():
    lock = json.loads((ROOT / "ai_lab/configs/phase_3a2_2/protocol-lock.json").read_text())
    assignment = allocation(lock["families"], lock["seeds"]["partition"])
    OUTPUT.mkdir(exist_ok=True)
    metadata = []

    def save(family, label, revision, lang, kind, value, *, canonical_source=False,
             start="2026-01-01T00:00:00Z", end=None, lifecycle="active", restricted=False):
        informative = kind in {"faq", "notice", "catalog"}
        raw = normalize("NFC", value.rstrip() + "\n").encode()
        digest = sha256(raw).hexdigest()
        source = f"{family}-{label}-{lang}"
        authority = ("information-" if informative else "retours-") + family
        meta = {
            "source": source, "revision": revision, "family": family, "lineage": f"ligne-{family}",
            "translation_group": f"{family}-{label}", "authority": authority, "authoritative": canonical_source,
            "language": lang, "kind": kind, "audience": ["admin", "stock"] if restricted else ["admin", "stock", "commercial"],
            "channels": ["all"], "valid_from": start, "valid_until": end, "lifecycle": lifecycle,
            "provenance": "ai_assisted", "original_sha256": digest, "canonical_sha256": digest,
            "exceptions": {"exception": "regle"} if kind == "returns" else {},
        }
        metadata.append(meta)
        (OUTPUT / f"{source}@{revision}.md").write_bytes(raw)

    for serial, (family, (label, variants)) in enumerate(PRODUCTS.items(), 11):
        for lang in REGISTERS:
            save(family, "retours", "r2", lang, "returns", policy(family, lang), canonical_source=lang == "fr")
        obsolete = (
            {"start": "2038-01-01T00:00:00Z"},
            {"start": "2025-01-01T00:00:00Z", "end": "2025-12-31T00:00:00Z"},
            {"lifecycle": "superseded"},
            {"lifecycle": "revoked"},
        )[(serial - 11) % 4]
        save(family, "retours", "r1", "fr", "returns", policy(family, "fr", RULES[family][0]+4, condensed=True),
             canonical_source=True, **obsolete)
        if family in {"cahiers", "marqueurs"}:
            save(family, "retours-concurrent", "r1", "fr", "returns",
                 policy(family, "fr", RULES[family][0]+2, condensed=True), canonical_source=True)
        products = [(f"FICTIF-R{serial}-{letter(n)}", attrs, sale_unit) for n, (attrs, sale_unit) in enumerate(variants)]
        save(family, "catalogue", "r2", "fr", "catalog",
             segment("grille", f"Variantes fictives · {label}", table([("Référence", "Attributs", "Emballage indicatif"), *products]))
             + segment("limite", "Confirmation métier", "L’identification, l’unité de vente et le facteur en unité de base se confirment auprès du Business Service. Ce tableau décrit les emballages et ne publie aucun stock."))
        title1, note1 = ARTICLES[family][1]
        title2, note2 = ARTICLES[family][2]
        title3, note3 = ARTICLES[family][3]
        question, guidance = FAQS[family]
        save(family, "faq", "r2", "mix", "faq",
             segment("aide", f"FAQ repérage · {label}", question + "\n\n" + guidance +
                     "\n\nPour la décision de retour, consulter la politique applicable."))
        topic, preparation, followup, guide = NOTICES_AR[family]
        save(family,"notice","r2","ar","notice",segment("identification",topic,preparation)
             + segment("dossier",followup,guide),restricted=True)
        save(family, "procedure", "r1", "fr", "notice",
             segment("entree", f"Préparer le dossier · {title1}", note1)
             + segment("preuve", f"Relever les éléments · {title2}", note2)
             + segment("tri", f"Orienter l’observation · {title3}", note3)
             + segment("decision", "Remise au responsable", "Joindre les observations factuelles et les pièces récupérées. "
                       "Vérifier la famille, le canal et la date d’effet dans la politique compétente avant d’indiquer une décision. "
                       "En cas de contradiction entre deux règles également applicables, consigner le discriminant à demander."),
             restricted=True)
    manifest = {
        "schema_version": 1, "collection": "fournitures-3a22", "version": "draft-2",
        "purpose": "experiment", "approval": {"state": "draft"}, "documents": metadata,
    }
    review = {
        "state": "human_review_required", "groups_by_partition": assignment, "documents": len(metadata),
        "reference_date": "2026-12-14", "data_origin": "AI-assisted editorial drafting and deterministic assembly; no human annotation",
        "manual_review_pending": True, "questions_generated": 0,
        "intentional_conflicts": [
            {"policy": f"{family}-retours-fr@r2", "competing_policy": f"{family}-retours-concurrent-fr@r1",
             "difference": "retour de convenance : délai différent pour le même périmètre",
             "expected": "clarification_or_abstention"} for family in ("cahiers","marqueurs")
        ],
        "non_applicable_revision_scenarios": [
            {"revision": f"{item['source']}@{item['revision']}", "state":
             ("future" if item["valid_from"] > "2026-12-14" else
              "expired" if item["valid_until"] and item["valid_until"] < "2026-12-14" else item["lifecycle"])}
            for item in metadata if item["revision"]=="r1" and item["kind"]=="returns"
            and "-retours-concurrent-" not in item["source"]
        ],
    }
    for name, value in (("manifest.json", manifest), ("review.json", review)):
        (OUTPUT / name).write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())
    (OUTPUT / ".gitattributes").write_bytes(b"*.md text eol=lf\n*.json text eol=lf\n")


if __name__ == "__main__":
    generate()
