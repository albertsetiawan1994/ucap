"""Medan Hokkien for the prompts: how Medan people spell it in chat, and its words.

One text for every use (dictation, meetings, edits, notes, questions), so no language setting knows fewer words than
another. Sources: the word lists of belajarhokkienmedan, bahasahokkienkotamedan, bahasahokkienmedan and
jimmynewaddres (blogspot.com) and lister.co.id. There is no official spelling. Swear words are left out on purpose.
"""
from __future__ import annotations

WORDS = {
    "grammar": (
        "wa or gua (I), lu (you), i (he, she, it), walang (we), lu lang (you all), i lang (they), e (possessive: wa "
        "e = my; also can; shoes), kaki (self, alone), cit e (this one), pak lang (other people), pak kai (another "
        "one), kaliau (all), ai (want, like), gien (long for), mai (don't, don't want), bo (no, not, have no; also "
        "wife), em (not), emcai (don't know), emsi (is not), emka (don't dare), be (cannot; also buy, sell, horse), "
        "esai (may), besai (must not), e hiau (know how to), be hiau (don't know how to), mien (no need), u or uw "
        "(have, there is), si (is, yes; also four, die), liau (already, finished), boe or boi (not yet), aboe or "
        "aboi (not yet), kin (-ing, after a verb; also near), seng (first, before others; also ice, sour, count), "
        "kok (again, more), kak (with, to), ho (good; also give, for, by; rain), nak (like, as), ane (so, very; "
        "also like that), cekoe (extremely, after the adjective), khak (more), koe (than; also pass by; cake), ju "
        "(the more), tiok (right; after a verb: got), than (get, earn), pun (also), sicai (actually), kholeng "
        "(possible), siang (same), pepe (together)"),
    "questions": (
        "hamik (what), hamik su (what matter), hamang (who), talok (where, which), khi talok (where, where to), "
        "cumik (why, what's up), cumik su (what's wrong), cumik kin (doing what), ancua (how), kui (how many; also "
        "expensive; ghost), kui ce (how much, what price), kui lui (how much money), kui tiam (what time), pai kui "
        "(when, which day), kui jit (how many days), kui ku (how long), kui lang (how many people), si meh (is that "
        "so?), cin e a (really?), ai bo (want to?), esai bo (may I?)"),
    "time": (
        "tongkim (now), kia jit or kin jit (today), macai (tomorrow), au jit (day after tomorrow), came (last "
        "night, yesterday), kime (tonight), cakhi (morning), tiong thau (midday), epo (afternoon), ame (night), pua "
        "me (midnight), thama (just now), tan (wait; later), kuca (before, long ago), tempai (last time), opai "
        "(next time), cebanya (a moment), kok cebanya (in a moment), siong (often), tak pai (every time, always), "
        "tata jit (every day), tiam (o'clock; also shop; quiet; keep doing), ce tiam ceng (one hour), pua tiam ceng "
        "(half an hour), tiam sia (time), bo tiam sia (no time), jit (day), guek (month; also socks), ni (year), ca "
        "(early), ku (long, of time), se jit (birthday), pai it, pai ji, pai sa, pai si, pai go, pai lak (Monday to "
        "Saturday), lepai (Sunday, week)"),
    "numbers and money": (
        "it, ji, sa, si, go, lak, chit, pek, kau, cap (1 to 10), ce or cit (one, when counting), no (two, when "
        "counting), ce kai (one piece), no kai (two pieces), cap it (11), ji cap (20), jap go (25), sa cap (30), ce "
        "pak (100), pak go (150), no pak (200), ce cheng (1,000), ce ban (10,000), ban go (15,000), no ban "
        "(20,000), go ban (50,000), ce pak cheng (100,000), ce tiau (1 million), tiau pua (1.5 million), no tiau (2 "
        "million), cap tiau (10 million), ce pak tiau (100 million), pua (half; also move house), tun (rupiah), "
        "liap (counts round things), ki (counts long things; also phone), pao (pack), pai (times), lo (kilo; also "
        "road), te it (first), te ji (second), teboe (last), lui (money), keci (price), cuan (profit)"),
    "people": (
        "lang (person), kaki lang (one of us), tenlang or tenang lang (Chinese person), huana lang (native "
        "Indonesian), bikok lang (Westerner), jippun lang (Japanese), tiongkok lang (person from China), pasia lang "
        "(person from Jakarta), lau lang (parents, old people), tia (father), mama (mother), koko or ako (older "
        "brother), cici or aci (older sister), titi (younger brother), mei mei (younger sister), akong "
        "(grandfather), ama (grandmother), acek (uncle, older man), apek (old man), kuku (mother's brother), ai ai "
        "(auntie), chincia (relatives), ang (husband; also red), ailang (boyfriend, girlfriend), kia (child; also "
        "walk; afraid; mirror), gina (children), cabo (woman, girl), tapo (man, boy), cabo kia (daughter), siau "
        "lien (young), pengiu (friend), thau ke (boss), thau ke so (boss's wife), lau se (teacher), hakseng "
        "(student), tang su (coworker), sinse (traditional doctor), hogiak lang (rich person), kheng chat (police), "
        "chat (thief; also erase), mia (name)"),
    "body and health": (
        "singku (body), thau (head), thau mo (hair), bin (face), bakciu (eye), bakkia (glasses), bak iu (tears), pi "
        "khang (nose), hia (ear; also ant), chui (mouth; also crushed), ge (tooth), na au (throat), amkun (neck), "
        "chiu (hand), cia chiu (right hand), to chiu (left hand), chiu cai (finger), cingkak (nail), pakto (belly), "
        "kha (foot, leg), kha cai (toe), kacheng (buttocks), phoe (skin), mo (body hair, fur), huek (blood), lau "
        "huek (bleed), lat (strength), bo lat (weak), kua (sweat; also song; chase away), sim (heart), thia (hurt; "
        "also hear), thau thia (headache), pakto thia (stomach ache), phua pe (ill, fever), jip hong (caught a "
        "cold), au (vomit), hin (dizzy, confused), gatai (itchy), tua sin (pregnant)"),
    "food and drink": (
        "ciak (eat), lim (drink), pui or peng (rice, meal), cha pui or cha peng (fried rice), bi (raw rice; also "
        "smell), bak (meat), tu bak (pork), gu bak (beef), ke bak (chicken meat), hu (fish; also have time to), he "
        "(shrimp), cim (crab; also kiss), nui or neng (egg), chai (vegetables), theng (soup; also stop), hiam chio "
        "(chili), iam (salt), o cio (pepper), iu (oil, petrol), hun (flour, powder, smoke), hong lai (pineapple), "
        "cui (water), kun cui (drinking water), leng cui (cold water), teh leng (iced tea), seng khok (ice cubes), "
        "gu leng (milk), ciu (alcohol), hun ki (cigarette), suk hun ki (smoke a cigarette), ho ciak (tasty), ho lim "
        "(nice to drink), hiam (spicy), kiam (salty; also less, too little), ti (sweet), pa (full; also slap), iau "
        "(hungry), chui ta (thirsty), sek (ripe, cooked), tham ciak (greedy for food)"),
    "house and things": (
        "chu (house), mui or meng (door; also ask), thanga (window), pang keng (room), cui pang or ca ekeng "
        "(toilet), to kha (floor), kau i (chair), tok teng (table), tu (cupboard; also pig), seng tu (fridge), hoe "
        "(lamp, fire; also goods; years old), tien (electricity), tok hoe (light on), sit hoe (light off), sit tien "
        "(power cut), hongsi (fan), tiense (TV), ka tien (make a phone call), cim thau (pillow), mokin (towel), po "
        "(cloth), poa (plate), khau kiong (spoon), ciama (fork), to (knife; also soil), kato (scissors), chua "
        "(paper; also snake), te poi (glass, cup), kuan (bottle), yang pit (pencil), chek (book), chek pao (school "
        "bag), sa (shirt), kho (trousers), kun (skirt), hengtua (sandals), chiu pio (watch), lien (necklace, "
        "chain), phang cui (perfume), nanak (doll), mikkia or bikkia (thing), phiau (brand), motopit (motorbike), "
        "moto (car), chia (vehicle), hoe chia (train), poe ki (plane), hi (film), siau eng (photo), hip siau eng "
        "(take a photo)"),
    "places": (
        "cepeng (here), hopeng (there), labin (inside), lo khau (outside), lauteng (upstairs, above), ete (below), "
        "thau ceng (front), aboe (behind), tui bin (opposite), kepiak (next to, next door), ui (place; also "
        "yellow), pasat (market), Pasia (Jakarta), Jippun (Japan), Tiongkok (China), khang (hole, river), to sua "
        "(mountain)"),
    "nature, animals, colours": (
        "lok ho (it rains), hong (wind), jit thau (sun), to hun (dust), hiok (leaf), hua (flower), kau (dog; also "
        "nine; arrive, until; enough), niau (cat), niau chu (mouse), gu (cow), ke (chicken; also add), chiau "
        "(bird), lau kau (monkey), lau ho (tiger), pek tho (rabbit), bang (mosquito), che (green; also get up), o "
        "(black), pek (white; also peel)"),
    "verbs": (
        "khi (go; also at), lai (come), chut (go out), jip (enter), tui or teng (go home), cau (leave, run), kia "
        "kia (take a walk), khun (sleep), khun tiok (fall asleep), theng chuan (rest), huak bang (dream), kong "
        "(say), kong ua (talk), kongko (chat), kong chio (joke), in (answer), thia tiok (hear), thia ua (obey), "
        "khua (look), khua tiok (see), cai (know; also pick up), bengpek (understand), siong sin (believe), siopi "
        "(assume), sio (think; also hot to touch; each other), sio tiok (remember), beki (forget), eki (keep in "
        "mind), pat (know someone, ever), tu tiok or tu than (meet), ok (learn), ok chek (study), thak chek (read, "
        "go to school), sia (write; also voice), ji (writing), ka (teach; also bite; cut; dare), co (do, make), "
        "cokang (work), kang (job), co seng li (do business), heng (pay), ciok (borrow), khiam (owe), tho (ask "
        "for), tho gia (steal), gia (take), cak (bring), sang (deliver), cio (invite), ci (treat, feed), hek (put), "
        "keng (choose; also lift), choe (look for), phak bo (lost), toe (follow), cham (join, mix), ua (change, "
        "swap; also words), khui (open), kham (close), sak (push; also boil), long tiok (bump into), phak (hit), "
        "ceng (punch), tim (kick), te (press; also short), liak (catch), gim (hold), lam (hug), chit (wipe; also "
        "seven), se (wash; also small), sau (sweep), phak sa (dry clothes), cheng (wear; also thousand), thau (take "
        "off), cik (fold; also broken), pit (burst), puakto or siakto (fall down), thiaubik (hide), li (play), lik "
        "tho (fool around), keke (pretend), thiau ti (on purpose), khan (drive), cu (cook), cien (fry), cha "
        "(stir-fry), ciet (slice), buak (spread), cun (be left over), uak (alive), cang ek (bathe), pang jio "
        "(urinate), pang sai (defecate), kio (call, tell to), jang (shout), me (scold; angry), hau (cry), chio "
        "(laugh), chio kua (sing), thiau bu (dance), iu cui (swim), poe (fly), phien (cheat, lie), kek (tease), kek "
        "sim (upset), kek hun (marry), tua (live; also big), koe sin (pass away), pien (become), iong (use; also "
        "strong), liauli (take care of), ko (look after), chin (weigh), chap siau (don't care about), pai sin "
        "(pray), su (lose; also matter)"),
    "adjectives": (
        "phai (bad), bai or phai khua (ugly), ho khua (nice to look at), sui (pretty), ientao (handsome), chubi "
        "(cute), teng (long; also hard), khuai (fast), ban (slow), hui (far), phi (cheap), sin (new; also god), lau "
        "(old), song (fun, feels good), sien (bored), chuan (tired), juak (hot weather), leng (cold), hang (warm), "
        "tam (wet), ta (dry), pui (fat), san (thin), gau (clever), gong (stupid), siau (crazy), kuai (sly), kiam "
        "siap (stingy), hau lien (arrogant), kue ku (show-off), kolau (fierce), cho lo (rude), chut mia (famous), "
        "phaisi (naughty), auban (stubborn), pintua (lazy), kut lat (hard-working), huahi (happy), khaksien "
        "(pitiful), chicham (poor, miserable), ce (many; also quiet), tampok (a little), tang (heavy), kit (thick), "
        "ek (narrow), an (tight), ciam (sharp), tit (straight), am (dark), beng (clear), luan (messy, noisy), lau "
        "juak (lively, crowded), mahuan (troublesome), khangkho (difficult), eng (easy; also free, not busy), bo "
        "eng (busy), gam (suitable), cengli (fair, reasonable), laksam (dirty), cengkhi (clean), phang (smells "
        "good), chau (smells bad), nyam (sticky), biso (smell), khuan (style), isu (meaning, intention), uihiam "
        "(dangerous), cin (true, serious)"),
    "phrases": (
        "kamsia (thank you), mien khek khi (you're welcome), paiseh (sorry, shy), kiong hi (congratulations), sio "
        "sim (take care), sio sim khi lo (careful on the road), bo cumik su or biaukin (no problem), lu ho bo (how "
        "are you?), lu le (and you?), ciak liau boe or ciak pa boe (have you eaten?), ciak kin (eating now), wa cau "
        "seng (I'm off), tan seng (wait first), khame la (hurry up), thai ca (too early), ho la (okay), holiau "
        "(done), cinchai (whatever, up to you), mai ane la (don't be like that), bo ane la (not like that), chap "
        "siau i (never mind him), popi (hopefully), miacui (lucky), bo kang co (nothing to do), bo iong (useless), "
        "nge nge (by force), sisua lai (carelessly)"),
}
WORD_LIST = "\n".join(["Medan Hokkien words by topic, with their meaning (one spelling can have several meanings):",
                       *(f"- {topic}: {words}" for topic, words in WORDS.items())])

RULE = (
    "Medan Hokkien (spoken in Medan, North Sumatra; close to Penang Hokkien) is written in the informal Latin "
    "spelling Medan people use in chat, not in Chinese characters, without tone marks and without a romanization in "
    "parentheses. Hokkien words are written exactly as they were said, word for word. Never translate them and "
    "never swap one for an Indonesian, Malay, English or Mandarin word that sounds similar (e.g. 'cai' is not "
    "'cari', 'bo' is not 'bos', 'ciak' is not 'cak', 'hamik' is not 'hamil'); the writing style never changes them "
    "either. Short Hokkien words such as e, em, a, u, i, bo, ho, la are real words, not fillers: 'wa em cai' means "
    "the opposite of 'wa cai'. Spelling: c, k, p, t are said without a puff of air and ch, kh, ph, th with one (cit "
    "= one, chit = seven). A word that stops short ends in k (ciak, pek, thak). Nasal vowels get no n and no mark "
    "(sa, thia, kia, not san, thian, kian). Taiwanese words in -ng end in -ui or -eng here: mui or meng, pui or "
    "peng, nui or neng; write the one you hear. For a Hokkien word that is not in the list, spell its sound the "
    "same way: Taiwanese ts or ch is c, tsh or chh is ch, final -h is k, oa is ua. Mixed sentences look like this: "
    "'Wa ai khi pasat, lu ai toe bo?', 'Thau ke kong barangnya boe kau, tan macai la.', 'Kia jit wa bo eng, soalnya "
    "ada meeting di kantor.', 'File-nya wa email ho lu, lu khua seng.' The most common words are listed below.")

LANGS = ("auto", "nan", "nan_mdn")  # language settings whose text may contain Hokkien


def word_list(language: str) -> list[str]:
    """For prompts that listen, wherever RULE applies. A section of its own: inside RULE it would bury other rules."""
    return ["", WORD_LIST] if language in ("auto", "nan_mdn") else []


def meaning_hint(language: str) -> list[str]:
    """For prompts that read or change text which may contain Hokkien: edits, meeting notes, questions."""
    if language not in LANGS:
        return []
    return ["The text may contain Medan Hokkien in Latin chat spelling. Hokkien words keep their Hokkien meaning: "
            "never read them as a similar-looking Indonesian, Malay or English word. When translating, translate by "
            "that meaning; if you are not sure what a Hokkien word means, keep it unchanged instead of guessing.\n"
            + WORD_LIST]
