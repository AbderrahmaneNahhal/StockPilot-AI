"""AI-assisted editorial specifications for the review-only fictional corpus."""

# Each tuple follows the same interpretation in all four languages:
# duration, proof, canal, condition for eligibility, exception, defect.
RULES = {
    "cahiers": (
        14,
        ("Ticket ou référence du retrait associée à la même ligne de vente.", "الإيصال أو مرجع التسلم المرتبط بنفس بند البيع.", "Jib ticket wla numéro dyal retrait li mrebout b nafs sster dyal chra.", "Ticket ou numéro de retrait, khas yban nafs sster dyal chra."),
        ("Retour au comptoir où le cahier a été retiré.", "الإرجاع في شباك تسلم الدفتر.", "Rje3 l nafs lguichet fin khditi dftar.", "Retour f nafs comptoir de retrait."),
        ("Un cahier complet à pages vierges est recevable, même si le film transparent a été retiré.", "يقبل الدفتر الكامل ذو الصفحات البيضاء ولو نزع غلافه الشفاف.", "7yad plastique ma fih bas ila dftar kamel w wra9o ba9yin byadin.", "Film ouvert ma fih bas : dftar complet, pages vierges."),
        ("Une page annotée, détachée ou arrachée exclut le retour de convenance.", "الكتابة على صفحة أو فصلها أو تمزيقها يمنع الإرجاع الاختياري.", "Ila ktebti f chi wer9a, 7yedtiha wla t9et3at, ma kaynch retour 3adi.", "Page mktouba, retirée wla déchirée : retour de convenance refusé."),
        ("Un cahier livré avec un feuillet manquant suit le contrôle de fabrication.", "الدفتر المسلم بورقة ناقصة يحال إلى فحص التصنيع.", "Ila dftar t3ta lik na9es wer9a mn lwel, kaymchi l contrôle dyal ssna3a.", "Wer9a na9sa mn nhar retrait : contrôle fabrication séparé."),
    ),
    "ramettes": (
        21,
        ("Justificatif de commande et trace de remise du colis sur la même référence.", "إثبات الطلب وسجل تسليم الطرد لنفس المرجع.", "Khass preuve dyal commande w trace dyal taslim, bjouj 3la nafs référence.",
         "Preuve commande w trace de livraison khas ykounou 3la nafs référence."),
        ("Demande depuis le canal d’expédition associé à la commande.", "يقدم الطلب عبر قناة الشحن المرتبطة بالطلبية.", "Dfe3 talab f nafs canal li tsiftat mno commande.", "Demande via canal d’expédition dyal commande."),
        ("Ouvrir le carton d’expédition est permis si chaque enveloppe intérieure est intacte.", "فتح كرتون الشحن جائز إذا بقي كل غلاف داخلي سليما.", "T9der t7ell carton kbir. Kol ramette khas lghlaf dyalha yb9a msdoud.", "Carton de transport ouvert OK, enveloppes des ramettes msdoudin."),
        ("Une enveloppe intérieure ouverte exclut le retour de convenance.", "الغلاف الداخلي المفتوح يمنع الإرجاع الاختياري.", "Ila t7ell lghlaf dyal ramette, hadi katkhrej mn retour 3adi.", "Enveloppe intérieure t7ellat : pas de retour de convenance."),
        ("Un déchirement causé pendant la livraison est examiné à part si signalé à la remise et documenté avec le justificatif.", "يفحص تمزق النقل منفصلا إذا سجل عند التسليم وأرفق بإثبات الطلب.", "Ila lghlaf t9et3 f transport, sjejelha mlli twssel w zid preuve commande bach ychofoha bou7dha.", "Déchirure transport : signalement f taslim + justificatif pour contrôle distinct."),
    ),
    "blocs-notes": (
        12,
        ("Bon de retrait nominatif fictif ou ticket dont la ligne identifie le bloc.", "وصل التسلم الخيالي أو إيصال يظهر فيه بند الدفتر.", "Bon dyal retrait wla ticket fih sster dyal had lbloc.", "Bon de retrait wla ticket li fih référence du bloc."),
        ("Retour au point de retrait, quelle que soit l’origine de la réservation.", "الإرجاع في نقطة التسلم أيا كانت قناة الحجز.", "Jib lbloc fin khditih, wakha réservation dertiha mn jiha khra.", "Retour au point de retrait, même ila réservation jat mn canal akhor."),
        ("Le bloc standard peut être ouvert si toutes les feuilles sont présentes et vierges.", "يجوز فتح الدفتر العادي إذا كانت جميع الأوراق موجودة وبيضاء.", "T7ell lbloc l3adi ila mazal fih ga3 wra9o w ma ktebti f 7ta wer9a.", "Bloc standard ouvert possible ila toutes les feuilles ba9yin vierges."),
        ("Un bloc personnalisé est exclu même si son film est intact.", "الدفتر المخصص مستثنى ولو كان غلافه سليما.", "Ila lbloc mkhssous b chi tssmiya, ma kayrje3ch wakha plastique ba9i msdoud.", "Bloc personnalisé hors retour, même ila film msdoud."),
        ("Une reliure décollée à la remise relève d’un constat de défaut séparé.", "انفصال التجليد عند التسلم يخضع لفحص عيب مستقل.", "Ila tfr9at reliure mn lwel, ddir biha dossier dyal l3ib bou7dou.", "Reliure décollée f taslim : dossier défaut séparé."),
    ),
    "stylos": (
        8,
        ("Confirmation de livraison et ligne de commande indiquant l’unité de vente.", "تأكيد التسليم وبند الطلب الذي يحدد وحدة البيع.", "Khass confirmation dyal taslim w sster li kaygol chno tba3 : stylo wla pack.", "Confirmation livraison + ligne qui montre l’unité vendue, stylo wla pack."),
        ("Pour une vente à distance, déposer après accord du canal de commande.", "في البيع عن بعد يسلم المرتجع بعد موافقة قناة الطلب.", "Ila chriti mn b3id, khod l'accord mn canal dyal commande qbel dépôt.", "À distance : tsewwel canal commande qbel ma tdeposer."),
        ("Le carton extérieur peut être ouvert, mais tous les sachets vendus en lot doivent rester complets et scellés.", "يمكن فتح الكرتون الخارجي لكن أكياس المجموعة المبيعة يجب أن تبقى كاملة ومختومة.", "7ell carton ila bghiti, walakin sachets dyal pack khas kol wa7ed yb9a kamel w msdoud.", "Carton extérieur ouvert admis, sachets du lot kamlin w msdoudin."),
        ("Un sachet du lot ouvert ou un stylo retiré exclut le retour de convenance du lot.", "فتح كيس من المجموعة أو نزع قلم يمنع إرجاع المجموعة اختياريا.", "Ila t7ell chi sachet wla tkhda chi stylo, pack kamel ma kayrje3ch b retour 3adi.", "Sachet t7ell wla stylo na9es : le lot n’est plus éligible."),
        ("Une fuite d’encre peut être instruite pour un seul stylo dans le dossier défaut.", "يمكن فحص تسرب الحبر لقلم واحد ضمن ملف العيب.", "Stylo kayserreb l7ber ? Ymken tdir dossier 3ib ghi 3la dak stylo.", "Fuite d’encre : dossier défaut possible sur stylo wa7ed."),
    ),
    "crayons": (
        10,
        ("Ticket du comptoir avec référence de la trousse ou du paquet, plutôt que le code d’un crayon isolé.", "إيصال الشباك بمرجع العلبة أو الحزمة بدل رمز قلم واحد.", "Ticket dyal comptoir khas fih référence dyal lboita wla paquet, machi dyal 9lem bo7do.", "Ticket avec référence paquet, bla ma t3awwed code d’un crayon isolé."),
        ("Déposer l’unité de vente au comptoir émetteur du ticket.", "تسلم وحدة البيع في الشباك الذي أصدر الإيصال.", "Di nafs lboita l comptoir li 3tak ticket.", "Jib l’unité vendue au comptoir qui a sorti le ticket."),
        ("La bande de fermeture doit être intacte et le lot complet.", "يجب أن يبقى شريط الإغلاق سليما وأن تبقى المجموعة كاملة.", "Bande dyal fermeture khas tkon ma t9et3atch w pack kamel.", "Bande d’origine ma m9to3ach et lot complet."),
        ("Une bande retirée exclut le retour de convenance, même si aucun crayon ne manque.", "نزع شريط الإغلاق يمنع الإرجاع الاختياري ولو لم ينقص أي قلم.", "Ila 7yedti lbanda, ma kayrje3ch b retour 3adi, 7ta ila ga3 l9lam kaynin.", "Fermeture retirée : refus même ila ma na9es 7ta crayon."),
        ("Un crayon cassé derrière une bande intacte relève d’un défaut signalé.", "القلم المكسور وراء شريط سليم يخضع للتبليغ عن عيب.", "Ila kayban 9lem mksor w lbanda salma, sjejel l3ib.", "Crayon mksor sous bande intacte : circuit défaut."),
    ),
    "marqueurs": (
        6,
        ("Justificatif portant la palette du coffret et le canal d’achat.", "إثبات يبين مجموعة ألوان العلبة وقناة الشراء.", "Ticket khas ybayyen palette dyal lcoffret w mn fin tchra.", "Justificatif palette + canal mn fin tchra."),
        ("La demande suit le canal initial. Un achat à la borne ne se traite pas comme une commande web.", "يتبع الطلب قناة الشراء الأولى. شراء المحطة مستقل عن طلب الويب.", "Talab kaytbe3 mn fin chriti. Borne machi hiya commande web.", "Demande f canal initial, borne ≠ web."),
        ("Coffret complet avec toutes ses couleurs et ses bouchons, sous fermeture intacte.", "يجب أن تكون العلبة كاملة الألوان والأغطية وتبقى مختومة.", "Coffret khaso kol lon w kol bouchon w fermeture ma m7ellolach.", "Palette kamla, bouchons kamlin, fermeture msdoda."),
        ("Une couleur remplacée ou un bouchon manquant exclut le retour de convenance.", "استبدال لون أو نقص غطاء يمنع الإرجاع الاختياري.", "Ila bddlti loun wla na9es bouchon, ma kaynch retour 3adi.", "Couleur remplacée wla bouchon na9es : retour refusé."),
        ("Un marqueur sec à la première ouverture suit le circuit des défauts.", "القلم الجاف عند الفتح لأول مرة يحال إلى فحص العيوب.", "Ila lmarqueur nachef f awel ma t7ell, sjejel 3ib.", "Marqueur nachef dès ouverture : dossier défaut."),
    ),
    "classeurs": (
        20,
        ("Reçu où figurent format et capacité du classeur, ou duplicata de la même ligne.", "إيصال يبين قياس المصنف وسعته أو نسخة من نفس البند.", "Reçu fih format w sa3a dyal classeur, wla copie dyal nafs sster.", "Reçu avec taille et capacité, ou duplicata dyal nafs ligne."),
        ("Pour une commande téléphonique, accord préalable avant remise ; achat comptoir au comptoir.", "لطلب الهاتف يلزم اتفاق قبل التسليم، وشراء الشباك يعاد إلى الشباك.", "Commande téléphone khas l'accord qbel ma tjibha. Ila chriti f comptoir, rje3 l comptoir.", "Par téléphone, accord avant remise ; comptoir kaytbe3 comptoir."),
        ("On peut ouvrir la protection et essayer les anneaux à vide sur un article standard.", "يمكن فتح الغطاء وتجربة الحلقات من دون أوراق للمنتج العادي.", "T9der t7ell protection w tjerrb l7la9at bla wra9 ila classeur standard.", "Protection ouverte et essai des anneaux bla wra9 admis."),
        ("Une étiquette personnalisée collée ou des perforations d’usage rendent le retour de convenance irrecevable.", "ملصق مخصص مثبت أو ثقوب الاستعمال تمنع الإرجاع الاختياري.", "Ila lse9ti étiquette m5sssa wla derti t9ob dyal l'isti3mal, ma kayrje3ch 3adi.", "Étiquette m5sssa collée ou traces de perforation : refus de convenance."),
        ("Un anneau désaxé à l’achat relève du contrôle de défaut.", "الحلقة غير المتوازنة وقت الشراء تخضع لفحص عيب.", "Ila l7la9a m3ewja mn nhar chra, hadi katmchi l contrôle dyal l3ib.", "Anneau m3ewj dès l’achat : dossier défaut."),
    ),
    "chemises": (
        16,
        ("Référence du lot sur le reçu et liste de comptage renseignée au dépôt.", "مرجع المجموعة في الإيصال وقائمة الجرد عند الإيداع.", "Ref dyal lot f reçu w liste dyal l3edd mlli tdeposi.", "Référence du lot f reçu + liste de comptage au dépôt."),
        ("Dépôt au point d’enlèvement initial, après comptage.", "الإيداع في نقطة التسلم الأصلية بعد العد.", "Diha l point fin khditiha, w 3edd ga3 les pièces.", "Dépôt f point d’enlèvement, après comptage confirmé."),
        ("Une bande ouverte est admise si toutes les chemises et la bande sont présentées.", "يقبل الشريط المفتوح إذا قدمت كل الحافظات والشريط.", "Lbanda t7ellat ma fih bas, ila jbti ga3 chemizat m3a lbanda.", "Bande ouverte admise ila ga3 les chemises et la bande sont là."),
        ("Un lot incomplet ou composé de chemises mélangées est exclu du retour de convenance.", "المجموعة الناقصة أو المختلطة مستثناة من الإرجاع الاختياري.", "Lot na9es wla khllti fih chemizat mn lot akhor ? Ma kaydouzch retour 3adi.", "Lot incomplet wla chemises mélangées hors retour de convenance."),
        ("La couture ouverte d’une chemise reçue est traitée à part, avec identification de l’article.", "الدرز المفتوح لحافظة مستلمة يفحص منفصلا مع تحديد القطعة.", "Ila lkhyata 7ella mn lwel, 3ayyen dik chemise bach ychofo l3ib bou7do.", "Couture 7ella à réception : identifier la pièce et faire un constat distinct."),
    ),
    "agrafes": (
        7,
        ("Ticket portant le calibre de la boîte ; un courriel sans ligne de vente ne suffit pas.", "إيصال يحمل مقاس العلبة؛ البريد الذي لا يذكر بند البيع لا يكفي.", "Ticket khas fih calibre dyal lboita. Mail bla sster dyal chra bo7do ma kaykfish.", "Ticket avec calibre requis. Mail sans ligne de vente ma kaykfish."),
        ("Retour au comptoir d’achat des boîtes conditionnées.", "الإرجاع في شباك شراء العلب.", "Rje3 l nafs comptoir li chriti mno lboita.", "Retour au comptoir d’achat dyal lboita."),
        ("La boîte doit être scellée et porter l’étiquette du calibre d’origine.", "يجب أن تبقى العلبة مختومة وتحمل ملصق المقاس الأصلي.", "Lboita khas tkon msdoda w l'étiquette dyal calibre hiya lli kant.", "Boîte msdoda, étiquette calibre d’origine présente."),
        ("Une boîte ouverte ou un mélange de calibres exclut le retour de convenance.", "فتح العلبة أو خلط المقاسات يمنع الإرجاع الاختياري.", "Ila 7elliti lboita wla khllti calibres, ma kaynch retour 3adi.", "Boîte t7ellat wla calibres mélangés : retour de convenance refusé."),
        ("Des bandes tordues dans une boîte scellée relèvent d’un défaut distinct.", "شرائط مشوهة داخل علبة مختومة تخضع لفحص عيب مستقل.", "Ila lbarrat m3ewjin w lboita kant msdoda, sjejel dossier 3ib bou7do.", "Bandes m3ewjin sous boîte scellée : constat distinct."),
    ),
}

HEADINGS = {
    "fr": ("Point de départ", "Pièces recevables", "Canal de dépôt", "État contrôlé", "Restriction d’éligibilité", "Constat de défaut"),
    "ar": ("بداية الأجل", "إثبات الشراء", "قناة الإرجاع", "حالة المنتج", "الاستثناء", "فحص العيب"),
    "darija-latn": ("Mlli kaybda l'ajel", "Chno khassek tjib", "Fin kaydar retour", "Kifach ykoun lproduit", "Fin katbdel l9a3ida", "Ila ban chi 3ib"),
    "mix": ("Délai après remise", "Justificatif dyal chra", "Canal de dépôt", "État dyal l’article", "Exception au retour", "Dossier l3ib"),
}

PRODUCTS = {
    "cahiers": ("cahiers", (("A5 · 96 pages · quadrillé", "unité"), ("A5 · 96 pages · ligné","lot"), ("A4 · 96 pages · quadrillé","carton"), ("A5 · 144 pages · quadrillé","lot"), ("A4 · 192 pages · ligné","unité"))),
    "ramettes": ("ramettes", (("A4 · 80 g/m² · blanc","paquet"), ("A4 · 90 g/m² · blanc","carton"), ("A3 · 80 g/m² · blanc","paquet"), ("A4 · 80 g/m² · ivoire","carton"), ("A3 · 100 g/m² · blanc","paquet"))),
    "blocs-notes": ("blocs-notes", (("A6 · lignes · encollé haut","unité"), ("A6 · blanc · encollé haut","lot"), ("A5 · lignes · spirale","paquet"), ("A5 · quadrillé · spirale","unité"))),
    "stylos": ("stylos", (("bleu · 0,5 mm · bille","unité"), ("bleu · 0,7 mm · bille","boîte"), ("noir · 0,5 mm · gel","lot"), ("rouge · 0,7 mm · bille","paquet"), ("bleu · 0,5 mm · gel","boîte"), ("noir · 0,7 mm · bille","carton"))),
    "crayons": ("crayons", (("HB · triangulaire · sans gomme","boîte"), ("HB · hexagonal · avec gomme","unité"), ("2B · hexagonal · sans gomme","lot"), ("H · triangulaire · sans gomme","paquet"))),
    "marqueurs": ("marqueurs et feutres", (("pastel · biseauté · papier","paquet"), ("pastel · fin · papier","boîte"), ("bleu · rond · tableau","unité"), ("assorti · biseauté · tableau","carton"), ("assorti · fin · papier","paquet"))),
    "classeurs": ("classeurs", (("A4 · capacité fine · dos 40 mm","unité"), ("A4 · capacité haute · dos 80 mm","carton"), ("A5 · capacité fine · dos 40 mm","unité"), ("A4+ · capacité haute · dos 80 mm","carton"), ("A4 · capacité moyenne · dos 60 mm","boîte"))),
    "chemises": ("chemises", (("A4 · rabats · rouge","lot"), ("A4 · rabats · translucide","paquet"), ("A5 · rabats · rouge","unité"), ("A4 · élastique · marron","lot"), ("A4 · élastique · bleu","carton"))),
    "agrafes": ("agrafes et accessoires", (("calibre fictif L24 · bandes courtes","boîte"), ("L24 · bandes longues","carton"), ("L26 · bandes courtes","boîte"), ("L26 · bandes longues","paquet"))),
}
