"""Medan Hokkien for the prompts: how Medan people spell it in chat, and its words.

One text for every use (dictation, meetings, edits, notes, questions), so no language setting knows fewer words than
another. There is no official spelling: words that only Medan people use are spelled as on belajarhokkienmedan,
bahasahokkienkotamedan, bahasahokkienmedan, jimmynewaddres (blogspot.com) and lister.co.id. Every other spelling was
derived with the rules in RULE from the pronunciation on en.wiktionary.org: Medan or Penang where given, else Zhangzhou,
else other Hokkien. Swear words are left out on purpose.
"""
from __future__ import annotations

import re
import unicodedata

WORDS = {
    "grammar": (
        "wa or gua (I), lu (you), i (he, she, it; round), walang (we), lu lang (you all), i lang (they), e (of, wa "
        "e = my; can; shoe; under; short, of people), kaki (self, alone), cit e (this one), pat lang (other "
        "people), pat kai (another one), tak lang (everybody), kaliau (all), cuan po (all of it), ai (want, like), "
        "gien (long for), mai (don't, don't want), bo (no, not, have no; wife; hat), em (not), emcai (don't know), "
        "emsi (is not), emka (don't dare), em tiok (wrong), be (cannot; buy; sell; horse), esai (may), besai (must "
        "not), e hiau (know how to), be hiau (don't know how to), mien (no need), eng kai (should), u or uw (have, "
        "there is), si (is, yes; four; die), liau (already, finished), boe or boi (not yet), aboe or aboi (not "
        "yet), kin (-ing after a verb; near; catty), seng (first, before others; ice; sour), kok (again, more; "
        "country), kak (with, to; corner), ho (good; give, for, by; rain), nak (like, as), na (if; blue), ane (so, "
        "very; like that), cekoe (extremely, after the adjective), khak (more), koe (than, pass by; rice cake), ju "
        "(the more), tiok (right; after a verb: got), than (get, earn), pun (also; capital, volume; divide, share), "
        "sicai (actually), kholeng (possible), siang (same; pair), pepe (together, equally), in ui (because), so i "
        "(so, therefore), it teng (certainly), cha put to (about, almost)"),
    "questions": (
        "hamik (what), hamik su (what matter), hamang (who), talok (where, which), khi talok (where, where to), "
        "cumik (why, what's up), cumik su (what's wrong), cumik kin (doing what), ancua (how), kui (how many; "
        "expensive; ghost), kui ce (how much, what price), kui lui (how much money), kui tiam (what time), pai kui "
        "(when, which day), kui jit (how many days), kui ku (how long), kui lang (how many people), si meh (is that "
        "so?), cin e a (really?), ai bo (want to?), esai bo (may I?)"),
    "time": (
        "tongkim (now), kia jit or kin jit (today), macai (tomorrow), au jit (day after tomorrow), came (last "
        "night, yesterday), kime (tonight), cakhi (morning), tiong tau (midday), epo (afternoon), ame (night), pua "
        "me (midnight), thama (just now), tan (wait; later), kuca (before, long ago), tempai (last time), opai "
        "(next time), cebanya (a moment), kok cebanya (in a moment), siong (often), tia tia (often, always), tak "
        "pai (every time, always), tata jit (every day), tiam (o'clock; shop; quiet, keep doing), ce tiam ceng (one "
        "hour), pua tiam ceng (half an hour), hun ceng (minute), tiam sia (time), bo tiam sia (no time), si kan "
        "(time), jit (day), guek (month), ni (year), kin ni (this year), ku ni (last year), me ni (next year), ca "
        "(early), ua (late; change, swap; words; bowl), ku (long, of time; old, of things; turtle), se jit "
        "(birthday), pai it, pai ji, pai sa, pai si, pai go, pai lak (Monday to Saturday), lepai (Sunday, week), "
        "sin cia (Chinese New Year), koe ni (celebrate New Year), cap go me (15th night of New Year), cheng beng "
        "(tomb-sweeping day), tiong chiu (Mid-Autumn), che it (first day of the lunar month), tua au jit (in three "
        "days), thau ca (early in the morning), au guek (next month), teng ko guek (last month), au lepai (next "
        "week), teng lepai (last week), bio (second; temple), am si (at night), sin ni (New Year), cap ji guek "
        "(December, last lunar month), cia guek (first lunar month)"),
    "numbers and money": (
        "it, ji, sa, si, go, lak, chit, pek, kau, cap (1 to 10), khong (zero), ce or cit (one, when counting), no "
        "(two, when counting), ce kai (one piece), no kai (two pieces), cap it (11), ji cap (20), jap go (25), sa "
        "cap (30), ce pak (100), pak go (150), no pak (200), ce cheng (1,000), ce ban (10,000), ban go (15,000), no "
        "ban (20,000), go ban (50,000), ce pak cheng (100,000), ce tiau (1 million), tiau pua (1.5 million), no "
        "tiau (2 million), cap tiau (10 million), ce pak tiau (100 million), pua (half; move house; plate), tun "
        "(rupiah), liap (counts round things), ki (counts long things; phone; note down), ciak (counts animals; "
        "eat), te (piece; tea; short; bag; ground; press; number in a row), keng (counts houses; choose; lift), pai "
        "(times; pray), lo (road; kilo), kong kin (kilogram), te it (first), te ji (second), teboe (last), lui "
        "(money), keci (price), sin sui (salary), li sek or li sit (interest), pun ci (capital), siau (bill, "
        "account; crazy), seng siau or sui siau (settle the bill), soe (tax), co (rent; do, make), cuan (profit), "
        "tio (sheet), chun (inch; spring; be left over), chiok (foot, ruler; mat), tiau (counts long things), bo ci "
        "(no money), siau pho (account book), hap tang or hap tong (contract), hang ceng (market price), khi ke "
        "(price goes up), lok ke (price goes down), ko hun (shares), tau cu (invest), phak ciet (discount), soe chu "
        "(rent a house), ek (hundred million; bath; narrow)"),
    "people": (
        "lang (person), kaki lang (one of us), tenlang or tenang lang (Chinese person), huana lang (native "
        "Indonesian), bikok lang (Westerner), jippun lang (Japanese), tiongkok lang (person from China), pasia lang "
        "(person from Jakarta), hok kien lang (Hokkien person), tio ciu lang (Teochew person), khek lang (Hakka "
        "person), lau lang (parents, old people), tua lang (adult), tia (father; wok), mama (mother), koko or ako "
        "(older brother), a hia (older brother), cici or aci (older sister), titi (younger brother), mei mei "
        "(younger sister), hia ti (brothers), ci muai (sisters), ci hu (older sister's husband), a so (older "
        "brother's wife), akong (grandfather), ama (grandmother), sun (grandchild), acek (uncle, older man), apek "
        "(old man), kuku (mother's brother), a ku (mother's brother), a ko (father's sister), a i (mother's "
        "sister), ai ai (auntie), chincia (relatives), ang (husband; red), ailang (boyfriend, girlfriend), sin pu "
        "(daughter-in-law), kia sai (son-in-law), kia (child; walk; afraid; mirror; send), gina (children), cabo "
        "(woman, girl), tapo (man, boy), cabo kia (daughter), hau se (son), siau lien (young), pengiu (friend), "
        "tang ok (schoolmate), tang su (coworker), chu pi (neighbour), lang khek (guest, customer), thau ke (boss), "
        "thau ke so (boss's wife), seng li lang (business person), kang lang (worker), lau se or lau su (teacher), "
        "hakseng (student), sinse (traditional doctor), lo kun (doctor), su ki (driver), hogiak lang (rich person), "
        "keng chat (police), chat (thief; erase), mia (name), i seng (doctor), lut su (lawyer), hau tio "
        "(headmaster), keng li (manager), thau ke nio (boss's wife), e lang (servant), tio lang (father-in-law), "
        "tio em (mother-in-law), ta kua (husband's father), ta ke (husband's mother), tit a (nephew, niece), siang "
        "se (twins), e a (baby), sio muai (younger sister), sio ti (younger brother), tua hia (eldest brother), tua "
        "ci (eldest sister), lau pe (father), lau bu (mother), ho su (nurse), sin lang (bridegroom), sin nio "
        "(bride), piau ko (older male cousin), ko tio (aunt's husband), i tio (aunt's husband), a cim (uncle's "
        "wife), a em (uncle's wife), a kim (uncle's wife)"),
    "body and health": (
        "singku (body), thau (head; take off), thau mo (hair), bin (face), bakciu (eye), bakkia (glasses), bak iu "
        "(tears), phi khang (nose), hia (ear; ant), chui (mouth; crushed), ge (tooth), cik (tongue; fold; broken), "
        "na au (throat), amkun (neck), keng thau (shoulder), chiu (hand; tree), cia chiu (right hand), to chiu "
        "(left hand), chiu cai (finger), cingkak (nail), pakto (belly), io (waist; goat), kut (bone), kha (foot, "
        "leg), kha cai (toe), kacheng (buttocks), phoe (skin; blanket; letter), mo (body hair, fur), huek (blood), "
        "lau huek (bleed), lat (strength), bo lat (weak), kua (sweat; song; chase away; hang), sim (heart), thia "
        "(hear; hurt), thau thia (headache), pakto thia (stomach ache), phua pe (ill, fever), sau (cough; sweep), "
        "kam mo (flu), lau sai (diarrhoea), jip hong (caught a cold), au (vomit), hin (dizzy, confused), gatai "
        "(itchy), tua sin (pregnant), iok (medicine; make an appointment), ciak iok (take medicine), phak ciam (get "
        "an injection), thau khak (head, mind), bak bai (eyebrow), bak sai (eye discharge, tears), chui khi "
        "(tooth), heng kham (chest), sim kua (heart, feelings), kha ciak (back), kha thau u (knee), kun thau "
        "(fist), huat sio (fever), lau phi (runny nose), khui to (have surgery), tiong hong (stroke), tiok siong "
        "(injured), cu sia (injection), theng jio pe (diabetes), huek ap (blood pressure), sin the (body, health)"),
    "food and drink": (
        "lim (drink), pui or peng (rice, meal), cha pui or cha peng (fried rice), moi (rice porridge), bi (raw "
        "rice; smell; taste), mi (noodles), bi hun (rice vermicelli), koe tiau (flat rice noodles), bak (meat), tu "
        "bak (pork), gu bak (beef), ke bak (chicken meat), sio bak (roast pork), cha sio (barbecued pork), bak cang "
        "(rice dumpling), bak kien (five-spice meat roll), pien sit (wonton), hu (fish; have time to), hu i (fish "
        "ball), he (shrimp), cim (crab; kiss), ak (duck), nui or neng (egg; soft), chai (vegetables, dish), ang "
        "chai thau (carrot), tau (bean; join, fit), tau hu (tofu), tau ge (bean sprouts), tau iu (soy sauce), chang "
        "(spring onion), suan thau (garlic), uan sui (coriander), theng (soup; sugar; stop), hiam cio (chili), iam "
        "(salt), o cio (pepper), cho (vinegar; rough), iu (oil, petrol; soft, fine), hun (flour, powder; smoke; "
        "cloud; hate), koe ci (fruit), hong lai (pineapple), kin cio or keng cio (banana), si kua (watermelon), kam "
        "(mandarin orange), suai (mango), liu lien (durian), pia (biscuit, cake), pao (steamed bun; pack), cui "
        "(water), kun cui (boiled drinking water), leng cui (cold water), teh leng (iced tea), seng khok (ice "
        "cubes), gu leng (milk), ciu (alcohol), hun ki (cigarette), suk hun ki (smoke a cigarette), ciak hun "
        "(smoke), ho ciak (tasty), ho lim (nice to drink), hiam (spicy), kiam (salty; less, too little), ti "
        "(sweet), kho (bitter; trousers), pa (full; slap), iau (hungry), chui ta (thirsty), sek (ripe, cooked; "
        "colour), tham ciak (greedy for food), huan cu (sweet potato), kio (ginger; call, tell to; bridge), phu to "
        "(grape), ke sit (chicken wing), ke thui (chicken thigh), kiam chai (salted vegetables), kiam hu (salted "
        "fish), tau kua (dried tofu), tang hun (glass noodles), tiam sim (snack), ca teng or ca tui (breakfast), am "
        "teng or am tui (dinner), ciak tau (have lunch), ciak am (have dinner), siau ia (supper), cia (bland; "
        "right, straight), chau seng or chau sui (gone off)"),
    "house and things": (
        "chu (house), mui or meng (door; ask), thanga (window), pang keng (room), cau kha (kitchen), cui pang or ca "
        "ekeng (toilet), tho kha (floor), kau i (chair), tok teng (table), min cheng (bed), tu (cupboard; pig; "
        "chopsticks), seng tu (fridge), hoe (fire, lamp; goods; years old), tien (electricity), tok hoe (light on), "
        "sit hoe (light off), sit tien (power cut), hongsi (fan), tiense or tien si (TV), tien ua (telephone), ka "
        "tien (make a phone call), tien nau (computer), cim thau (pillow), mokin (towel), ge bin (toothbrush), ge "
        "ko (toothpaste), po (cloth), khau kiong (spoon), te poe (tea cup), chiama (fork), to (knife; left; lie "
        "down), tho (soil; ask for), kato (scissors), cua (paper; snake), po cua (newspaper), poe (cup; fly; "
        "times), kuan (bottle, can; tall, high), yang pit (pencil), pit (pen; burst), chek (book), chek pao (school "
        "bag), sa (shirt), kun (skirt), hengtua (sandals), chiu pio (watch), chiu ci (ring), kim (gold), lien "
        "(necklace, chain), so si (key), ho sua (umbrella), phang cui (perfume), nanak (doll), mikkia or bikkia "
        "(thing), phiau (brand), ki khi (machine), motopit (motorbike), moto (car), chia (vehicle; please, treat "
        "someone), hoe chia (train), hong chia (bicycle), poe ki (plane), cun (ship), hi (film), sio eng or siau "
        "eng (photo), hip sio eng or hip siau eng (take a photo), sau chiu (broom), so (lock), ap (box), sa tu "
        "(wardrobe), gin (silver), thik (iron), po le (glass), phoe tua (belt), ho sa (raincoat), chia lun (wheel), "
        "thui (stairs, ladder)"),
    "places": (
        "cepeng (here), hopeng (there), labin or laibin (inside), lo khau (outside), lauteng (upstairs, above), lau "
        "kha (downstairs), ete (below), thau ceng (front), aboe (behind), tui bin (opposite), kepiak (next to, next "
        "door), cia peng (right side), to peng (left side), ui (place; yellow), pasat (market), gin hang (bank), ok "
        "teng (school), tua ok (university), lo kun chu (hospital), pe i (hospital), iok tiam (pharmacy), le pai "
        "teng (church), poe ki tio (airport), kong si (company), kang chio (factory), Pasia (Jakarta), Pin sia "
        "(Penang), Jippun (Japan), Tiongkok (China), kang (river; job), khang (hole; empty), hai (sea), sua "
        "(mountain; thread), pi (side; flat), teng (top; long; hard; order), hai pi (beach), khe (river), gua kok "
        "(abroad), sin ka po (Singapore), bikok (America), chai kuan (restaurant), lo teng (on the road), pi a "
        "(beside), tiong ui (middle), gua khau (outside)"),
    "nature, animals, colours": (
        "thi (sky), thi khi (weather), lok ho (it rains), im cui (flood), lui kong (thunder), hong (wind), jit thau "
        "(sun), guek nio (moon), che (star; green; raw; get up), tho hun (dust), tho sua (sand), hiok (leaf; stop, "
        "rest), hua (flower), chau (grass; smells bad), ciok thau (stone), kau (dog; nine; arrive, until; enough; "
        "monkey; thick), niau (cat), niau chu (mouse), gu (cow), ke (chicken; add; fake; low, short), ciau (bird), "
        "lau kau (monkey), lau ho (tiger), pek tho (rabbit), thang (insect; bucket), bang (mosquito), ka cuak "
        "(cockroach), kau hia (ant), o (black; taro), pek (white; eight; peel), te tang (earthquake), go (goose; "
        "five), ho sin (fly), leng (dragon; cold; milk), kau kia (puppy), ke kia (chick), ke kang (rooster), ke bu "
        "(hen), tu kia (piglet), phong mo chu (squirrel), ci (purple; stop)"),
    "verbs": (
        "khi (go, at; rise), lai (come; sharp), ce (sit; many), khia (stand), chut (go out), chut lai (come out), "
        "jip (enter), jip lai (come in), koe lai (come over), khi lai (get up), tui or teng (go home), tui lai or "
        "teng lai (come back), cau (leave, run; stove), kia kia (take a walk), khun (sleep), khun tiok (fall "
        "asleep), theng chuan (rest), huak bang (dream), kong (say), kong ua (talk), kongko (chat), kong chio "
        "(joke), in (answer; print), thia tiok (hear), thia ua (obey), khua (look), khua tiok (see), cai (know; "
        "pick up; again), bengpek (understand), siong sin (believe), siopi (assume), sio (think; hot to touch; each "
        "other; box), sio tiok (remember), beki (forget), eki (keep in mind), pat (know someone, ever), tu tiok or "
        "tu than (meet), ok (learn), ok chek (study), thak chek (read, go to school), kho chek (take an exam), sia "
        "(write; voice), ji (writing), ka (teach; bite; cut; dare), cokang (work), thau lo (job, work), co seng li "
        "(do business), khui hoe (have a meeting), tho lun (discuss), po ko (report), an pai (arrange), kai siau "
        "(introduce), hu cek (be responsible), chu li (handle), siu li (repair), pang bang (help), tau sa kang "
        "(help out), cun pi (prepare), siu (receive, collect), kau hoe (deliver goods), sang (deliver, give), heng "
        "(pay, pay back), ciok (borrow, lend), khiam (owe), tho gia (steal), gia (take, lift), thek (take), cak "
        "(bring), khiok (pick up), pho (carry in the arms), cio (invite; few), chi (feed, treat; try), hek (put), "
        "kheng (put away), choe (look for; steam), phak bo (lost), toe (follow), cham (join, mix), khui (open), "
        "kham (close), sak (push; boil), long tiok (bump into), phak (hit), phak phua (break), ceng (punch), tim "
        "(kick), liak (catch), gim (hold), lam (hug), pak (tie), chit (wipe; seven), se (wash; small), se ge (brush "
        "one's teeth), phak sa (dry clothes), cheng (wear; thousand), puakto or siakto (fall down), thiaubik "
        "(hide), li (play), thit tho or lik tho (play around), keke (pretend), thiau ti (on purpose), khan (drive; "
        "lead by the hand), khui chia (drive a car), that chia (traffic jam), cu (cook), cien (fry), cha (stir-fry; "
        "wood), chiet (slice), buak (spread), uak (alive), cang ek or cang cui (bathe), pang jio (urinate), pang "
        "sai (defecate), jiang (shout), me (scold, angry; night), hau (cry), chio (laugh; elephant), chio kua "
        "(sing), thiau bu (dance), iu cui or siu cui (swim), phien (cheat, lie), kek (tease), kek sim (upset), kek "
        "hun or kiet hun (marry), li hun (divorce), se kia (give birth), chut si (be born), tua (big; live), koe "
        "sin (pass away), pien (become), iong (use; strong), liauli (take care of), ko (look after), chin (weigh), "
        "chap siau (don't care about), pai sin (pray), sio hio (burn incense), su (lose; matter), huan lo (worry), "
        "lok lai (come down), lok khi (go down), khi khi (go up), chut khi (go out), jip khi (go in), koe khi (go "
        "over; past), khua ki (see), thia ki (hear), mui (ask), siu khi (angry), phai (carry on the back; bad), "
        "thua (drag), phak khui (open), phak ji (type), se ek (bathe), se sa (do the laundry), se ua (wash the "
        "dishes), se thau (wash one's hair), the (return, refund), puak (fall; gamble), thiau (jump), jiok (chase), "
        "hiok khun (take a rest), sia ji (write), ce chia (go by car), theng chia (park), lok chia (get off), khai "
        "si (begin), suak (finish, stop), kuat teng or kuat tia (decide), tong i (agree), huan tui (oppose), cham "
        "ka (take part), thong ti (notify), kai kuat (solve), kiam ca (check), lien lok (contact), kai (change, "
        "correct), long hui (waste), sio me (quarrel), sio phak (fight), phak sui or phak seng (plan), tak eng "
        "(promise), po ceng (guarantee), chiam mia (sign), be mikkia (go shopping), co hoe (together), ngek (pinch, "
        "clip), u eng (have time), sa kang (the same), chi khua (try and see)"),
    "adjectives": (
        "bai or phai khua (ugly), ho khua (nice to look at), ho chio (funny), sui (pretty; sour; count), ientau "
        "(handsome), chubi (cute), khuai (fast), ban (slow; ten thousand), hui (far), phi (cheap), siok (cheap), "
        "sin (new; god), lau (old; storey), song (fun, feels good), sien (bored), bo liau (boring), chuan (tired), "
        "juak (hot weather), hang (warm; grill), tam (wet), ta (dry), pui (fat), san (thin), gau (clever), gong "
        "(stupid), kuai (sly), kiam siap (stingy), hau lien (arrogant), kue ku (show-off), ke po (nosy), kolau "
        "(fierce), cho lo (rude), khek khi (polite), chut mia (famous), phaisi (naughty), auban (stubborn), pintua "
        "(lazy), kut lat (hard-working), huahi (happy), siong sim (sad), kin tio (nervous), khaksien or kho lien "
        "(pitiful), chicham (miserable), phai mia (hard life), ho mia (good life), tampok (a little), bo kau (not "
        "enough), tang (heavy), kit (thick), pok (thin, of things), khuak (wide), chim (deep), mua (full, of "
        "things), an (tight), ciam (sharp; needle), tit (straight), am (dark), beng (clear), cheng cho (clear, "
        "understood), luan (messy, noisy), lau juak (lively, crowded), mahuan (troublesome), khangkho (difficult), "
        "kan tan (simple), eng (easy; free, not busy), bo eng (busy), gam (suitable), cengli (fair, reasonable), "
        "laksam (dirty), chengkhi (clean), phang (smells good), nyam (sticky), biso (smell), khuan (style), isu "
        "(meaning, intention), tiong iau (important), iau kin (important, urgent), hong pien (convenient), uihiam "
        "or huihiam (dangerous), peng an (safe), kien khong (healthy), seng kong (succeed), cin (true, serious), "
        "chien (shallow), lau sit (honest), chong beng (smart), ko i (honest, kind), ho un (good luck), phai un "
        "(bad luck), uan ong (wronged), an cuan (safe), hok cap (complicated), tek piet (special), pho thong "
        "(ordinary), ki kuai (strange), kin kip (urgent), kho siok (a pity), bo chai (a waste), u hau (valid, it "
        "works), thiong (delighted), ho ka cai (luckily)"),
    "phrases": (
        "lu ho bo (how are you?), lu le (and you?), cai kien (goodbye), kamsia (thank you), to sia (thank you), "
        "mien khek khi (you're welcome), paiseh or phaise (sorry, shy), tui put cu (sorry), kiong hi "
        "(congratulations), kiong hi huat cai (New Year wish), se jit khuai lok (happy birthday), sio sim (take "
        "care), sio sim khi lo (careful on the road), ban ban lai (take it slow), bo cumik su or biaukin (no "
        "problem), bo iau kin (never mind), bo huat to (can't be helped), bo pan huat (no way), ciak liau boe or "
        "ciak pa boe (have you eaten?), ciak kin (eating now), chia ce (please sit), chia mui (may I ask), wa cau "
        "seng (I'm off), tan seng (wait first), tan cit e (wait a moment), khame la (hurry up), thai ca (too "
        "early), ho la (okay), holiau (done), cincai or chinchai (whatever, up to you), sui pien (as you like), u "
        "ia (it's true), bo ia (not true), mai ane la (don't be like that), bo ane la (not like that), chap siau i "
        "(never mind him), popi (hopefully), miacui (lucky), bo kang co (nothing to do), bo iong (useless), nge nge "
        "(by force), sisua lai (carelessly), ca an (good morning), am an (good night), bo su (nothing is wrong), it "
        "lo peng an (have a safe trip), sin ni khuai lok (happy New Year)"),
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
    "same way: Taiwanese ts or ch is c, tsh or chh is ch, final -h is k, oa is ua, oeh is uek, ian is ien. Mixed "
    "sentences look like this: 'Wa ai khi pasat, lu ai toe bo?', 'Thau ke kong barangnya boe kau, tan macai la.', "
    "'Kia jit wa bo eng, soalnya ada meeting di kantor.', 'File-nya wa email ho lu, lu khua seng.' The most common "
    "words are listed below.")

_LISTED = {w for words in WORDS.values()
           for w in re.findall(r"[a-z]+", re.sub(r"\([^()]*\)", "", words).replace(" or ", " ").lower())}
# words that make sure a sentence has Hokkien in it (none of them is a common Indonesian, English or French word)
_SURE = {"wa", "lu", "ciak", "khi", "bo", "boe", "boi", "liau", "hamik", "hamang", "cumik", "talok", "walang", "khua",
         "thia", "cai", "kong", "lim", "khun", "esai", "besai", "emcai", "tiok", "lang", "macai", "tongkim", "thama",
         "kamsia", "thau", "chu", "lui", "kak", "gua", "cokang", "tampok"}
_MARKED = re.compile(r"(?=[^\W\d_]*[\u0300-\u030d\u0358\u207f])[^\W\d_][\w\u0300-\u030d\u0358\u207f]*"
                     r"(?:-+[\w\u0300-\u030d\u0358\u207f]+)*")  # word with a tone mark somewhere, hyphens included


def _unmarked(text: str) -> str:
    return re.sub("[\u0300-\u030d\u0358\u207f]", "", text)


def _chat(word: str) -> str | None:
    """'Chia̍h-pá' -> 'Ciak pa': dictionary romanization in chat spelling; None when it is no Hokkien from the list."""
    parts = []
    for s in re.split("-+", _unmarked(word).lower()):
        s = re.sub("tsh|chh", "C", s).replace("ts", "c").replace("ch", "c").replace("C", "ch")
        s = re.sub(r"(?<=[aeioug])h$", "k", s).replace("oa", "ua").replace("ee", "e")
        s = re.sub(r"ia(?=[nt]$)", "ie", s).replace("oek", "uek")
        parts.append("em" if s == "m" else re.sub(r"^([^aeiou]*?)ng$", r"\1eng", s))
    joined = "".join(parts)
    out = joined if joined in _LISTED else " ".join(parts) if all(p in _LISTED for p in parts) else None
    return out and (out[0].upper() + out[1:] if word[0].isupper() else out)


def plain(text: str, language: str) -> str:
    """Chat spelling has no tone marks, but the models know Hokkien from dictionaries and let some slip through
    ('Lu tàng e lak bui'). Other languages keep their accents: in automatic mode only sentences that certainly contain
    Hokkien, and where every marked word is Hokkien, are changed."""
    if language not in ("auto", "nan_mdn"):
        return text
    t = unicodedata.normalize("NFD", text)
    marked = _MARKED.findall(t)
    if not marked:
        return text
    if language == "auto":
        words = re.findall(r"[a-z]+", " ".join(_chat(w) or "" for w in marked) + " " + _MARKED.sub(" ", t).lower())
        if not all(map(_chat, marked)) or len(_SURE.intersection(words)) < 2:
            return text
    return unicodedata.normalize("NFC", _MARKED.sub(lambda m: _chat(m.group(0)) or _unmarked(m.group(0)), t))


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
