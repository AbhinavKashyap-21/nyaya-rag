/** Problem questions with marking points. The patterns drive the instant, in-browser check. */

export type PointKind = "Issue" | "Rule" | "Application" | "Conclusion";

export interface MarkingPoint {
  id: string;
  kind: PointKind;
  text: string;
  /** The answer probably makes this point if every pattern matches somewhere in it. */
  signs: readonly RegExp[];
}

export interface Problem {
  id: string;
  title: string;
  topic: string;
  facts: string;
  ask: string;
  sources: readonly string[];
  points: readonly MarkingPoint[];
  trap: string;
}

const p = (id: string, kind: PointKind, text: string, ...signs: RegExp[]): MarkingPoint => ({ id, kind, text, signs });

export const PROBLEMS: readonly Problem[] = [
  {
    id: "phone", title: "The borrowed phone", topic: "Theft or breach of trust",
    facts: "Asha lends her phone to Bimal for one call. While holding it, Bimal decides to keep it, walks off and sells it that evening to Chetan for a tenth of its value. Chetan asks no questions, though the lock screen shows Asha’s photo and name.",
    ask: "What offences have Bimal and Chetan committed?",
    sources: ["BNS_2023_SEC_303", "BNS_2023_SEC_314", "BNS_2023_SEC_316", "BNS_2023_SEC_317"],
    trap: "Bimal received the phone with consent. Going straight to theft misses that.",
    points: [
      p("consent", "Issue", "Bimal got the phone with Asha’s consent, so whether this is theft at all is in question", /consent|permission|lent|willing/i, /theft|303/i),
      p("theft", "Rule", "Theft needs movable property taken out of another’s possession without consent, dishonestly", /possession/i, /dishonest/i),
      p("trust", "Rule", "Criminal breach of trust needs entrustment followed by dishonest conversion", /entrust/i, /breach of trust|316/i),
      p("convert", "Application", "Bimal formed the dishonest intention after getting the phone, and selling it was conversion", /conver|misappropriat|sold|sell/i, /after|later|then|subsequent|while/i),
      p("fallback", "Application", "If the loan was not entrustment, dishonest misappropriation still covers him", /314|misappropriat/i),
      p("stolen", "Rule", "Property criminally misappropriated or subject to breach of trust is stolen property under section 317", /317|stolen property|receiv/i),
      p("reason", "Application", "The very low price and the lock screen gave Chetan reason to believe it was stolen", /reason to believe|knew|suspic|low price|cheap|lock ?screen|photo/i),
      p("end", "Conclusion", "A clear conclusion on each of Bimal and Chetan", /bimal[\s\S]*(liable|guilty|commit)/i, /chetan[\s\S]*(liable|guilty|commit)/i),
    ],
  },
  {
    id: "blow", title: "One blow at the tea stall", topic: "Murder or culpable homicide",
    facts: "Dev and Eshan argue at a tea stall. Eshan insults Dev’s late mother in front of a crowd. Dev at once picks up a wooden stool and hits Eshan on the head once. Eshan dies in hospital the next day. The doctor says the injury was sufficient in the ordinary course of nature to cause death.",
    ask: "Is Dev guilty of murder?",
    sources: ["BNS_2023_SEC_100", "BNS_2023_SEC_101", "BNS_2023_SEC_105"],
    trap: "The medical evidence points to clause (c), but the answer does not end until the exceptions are tested.",
    points: [
      p("ch", "Rule", "Start with culpable homicide under section 100: death caused with the required intention or knowledge", /culpable homicide|\b100\b/i),
      p("cause", "Application", "Dev’s blow caused the death, even though Eshan died a day later", /caus/i, /blow|injur|hit|struck/i),
      p("clause", "Rule", "Section 101(c): the injury was intended and sufficient in the ordinary course of nature to cause death", /ordinary course of nature|101\s*\(c\)|sufficient/i),
      p("intent", "Application", "Whether Dev intended that injury: a stool, the head, but only one blow", /head|stool|weapon|single|one blow/i, /inten/i),
      p("provocation", "Rule", "Exception 1: grave and sudden provocation that takes away self-control", /provocation/i, /grave|sudden|self.?control/i),
      p("fight", "Rule", "Exception 4: a sudden fight, without premeditation, in the heat of passion and without undue advantage", /sudden fight|heat of passion|premeditat|exception 4/i),
      p("apply", "Application", "He acted at once on a public insult; whether an insult is grave enough is a question of fact", /insult/i, /immediate|at once|instant|question of fact|grave/i),
      p("end", "Conclusion", "Conclude between section 103 and section 105, and say which part of 105", /103|105|not amounting to murder/i),
    ],
  },
  {
    id: "investment", title: "The guaranteed return", topic: "Cheating or a broken contract",
    facts: "Farida tells Gopal she runs a licensed fund that doubles money in six months. No fund exists. Gopal gives her ₹5 lakh. She pays him ₹20,000 as a “first return” from his own money, then stops answering. Arrested, she says it was only a failed business and a civil dispute.",
    ask: "Advise on Farida’s criminal liability and her defence.",
    sources: ["BNS_2023_SEC_318", "BNS_2023_SEC_316"],
    trap: "A broken promise is not cheating by itself. Show the dishonesty at the start.",
    points: [
      p("issue", "Issue", "Whether this is cheating or only a breach of contract", /contract|civil/i, /cheat|318/i),
      p("deceive", "Rule", "Cheating needs deception that fraudulently or dishonestly induces delivery of property", /decei|decept/i, /induc|deliver/i),
      p("start", "Rule", "The dishonest intention must exist when the inducement is made", /begin|start|incept|outset|at the time|when she/i),
      p("facts", "Application", "No fund ever existed, so the statement was false when made", /no fund|did(?:n.t| not) exist|never exist|false|licen/i),
      p("return", "Application", "The “first return” came from his own money, which shows design and not business failure", /20,?000|first return|own money/i),
      p("section", "Rule", "Section 318(4) applies because property was delivered, with up to seven years", /318\s*\(4\)|seven years|7 years/i),
      p("cbt", "Application", "Breach of trust fits poorly because possession was obtained by deception from the start", /breach of trust|316|entrust/i),
      p("end", "Conclusion", "Farida is liable for cheating and the civil dispute defence fails", /liable|guilty|fail|reject/i),
    ],
  },
  {
    id: "burglar", title: "The night intruder", topic: "Private defence",
    facts: "At 2 a.m. Harish finds Imran climbing out of his kitchen window with a laptop. Imran is unarmed, drops the laptop when Harish shouts, and runs. Harish chases him into the street and stabs him in the back. Imran survives with a punctured lung.",
    ask: "Can Harish rely on private defence?",
    sources: ["BNS_2023_SEC_35", "BNS_2023_SEC_37", "BNS_2023_SEC_41", "BNS_2023_SEC_43", "BNS_2023_SEC_109"],
    trap: "The right existed at the window. Ask whether it still existed in the street.",
    points: [
      p("right", "Rule", "Section 35 gives a right to defend property against theft, robbery, mischief and criminal trespass", /35|private defen[cs]e|right to defend/i, /property/i),
      p("death", "Rule", "Section 41 lets that right reach causing death for listed offences, including house-breaking after sunset and before sunrise", /41|house.?break|night|sunset/i),
      p("ends", "Rule", "Section 43: against theft, the right lasts until the offender retreats with the property, help arrives or it is recovered; against house-breaking at night, only while the house-trespass continues", /43|retreat|recover|continu|end/i),
      p("limit", "Rule", "Section 37: no more harm than necessary", /necessary|37|proportion|excess/i),
      p("dropped", "Application", "Imran had dropped the laptop and was running, so the threat to property was over", /drop|ran|run|fled|flee|over/i),
      p("back", "Application", "A stab in the back during a chase of an unarmed man is not defensive", /back|chas|unarmed/i),
      p("offence", "Application", "Without the defence, consider grievous hurt by a weapon or attempt to murder", /109|118|117|attempt|grievous/i),
      p("end", "Conclusion", "Private defence probably fails for the stabbing", /fail|cannot|can.?t|not available|no right|unavailable|does not|exceed/i),
    ],
  },
  {
    id: "group", title: "Six at the warehouse", topic: "Group liability",
    facts: "Six workers go to a warehouse with sticks to break its shutters over unpaid wages. During the damage, one of them, Jatin, hits the guard, who suffers a fractured arm. Kiran, another of the six, stood outside as lookout and touched nobody.",
    ask: "Is Kiran liable for the guard’s injury?",
    sources: ["BNS_2023_SEC_189", "BNS_2023_SEC_190", "BNS_2023_SEC_191", "BNS_2023_SEC_116", "BNS_2023_SEC_3"],
    trap: "Not touching the guard does not answer the question. Membership does the work here.",
    points: [
      p("assembly", "Rule", "Five or more persons with an object listed in section 189 form an unlawful assembly", /five|six|189/i, /unlawful assembly/i),
      p("object", "Application", "Their object was mischief, an offence, so 189(1)(c) is met", /mischief|damage|shutter/i, /object/i),
      p("member", "Application", "Kiran knowingly joined and stayed, so the lookout is a member", /lookout|member|joined/i),
      p("rule190", "Rule", "Section 190: members are liable for offences done in prosecution of the common object or known to be likely", /190|prosecution of|likely/i),
      p("likely", "Application", "Carrying sticks to a guarded warehouse made injury to someone likely", /stick|guard/i, /likely|knew|foresee/i),
      p("fracture", "Rule", "A fracture is grievous hurt under section 116", /fractur/i, /grievous|116/i),
      p("rioting", "Rule", "Force used by one member makes every member guilty of rioting", /riot|191/i),
      p("end", "Conclusion", "Kiran is probably liable through section 190", /kiran[\s\S]*(liable|guilty)/i),
    ],
  },
  {
    id: "arrest", title: "Arrest at the door", topic: "Arrest and remand",
    facts: "Police arrest Leela at home at 9 p.m. without a warrant for cheating under section 318(4). They give no reason and tell no one. She is brought before a Magistrate 40 hours later. The station was 20 minutes from the court.",
    ask: "What rights were violated, and what should her lawyer argue?",
    sources: ["BNSS_2023_SEC_35", "BNSS_2023_SEC_43", "BNSS_2023_SEC_47", "BNSS_2023_SEC_48", "BNSS_2023_SEC_58"],
    trap: "There are at least four separate failures. List each with its own section.",
    points: [
      p("necessity", "Rule", "For offences punishable up to seven years, section 35 needs reasons that arrest is necessary", /35/i, /necess|reason|seven|7/i),
      p("notice", "Rule", "Otherwise the police should issue a notice to appear under section 35(3)", /notice/i),
      p("woman", "Rule", "Section 43 bars arresting a woman after sunset and before sunrise except in exceptional circumstances with a Magistrate’s permission, by a woman officer", /43|sunset|woman|night/i),
      p("grounds", "Rule", "Section 47: she must be told the grounds of arrest and any right to bail", /47|grounds/i),
      p("inform", "Rule", "Section 48: a relative or friend must be told", /48|relative|friend|family/i),
      p("hours", "Rule", "Section 58: no detention beyond 24 hours, leaving out travel time", /58|24|twenty.?four/i),
      p("apply", "Application", "40 hours cannot be explained by a 20-minute journey", /40|forty/i, /20|journey|travel|24/i),
      p("end", "Conclusion", "The arrest and detention were unlawful; seek release or bail", /unlawful|illegal|release|bail/i),
    ],
  },
  {
    id: "video", title: "The forwarded video", topic: "Electronic evidence",
    facts: "The prosecution’s only proof that Manav was at the scene is a CCTV clip copied from a shop’s recorder to a pen drive, then sent to police on WhatsApp. No certificate was filed. The shop owner refuses to sign one. The trial is still being heard.",
    ask: "Is the clip admissible, and what can the prosecution do?",
    sources: ["BSA_2023_SEC_63", "2020_INSC_453_PARA_59", "2020_INSC_453_PARA_45", "2020_INSC_453_PARA_57", "2020_INSC_453_PARA_32"],
    trap: "Khotkar was decided under section 65B of the Evidence Act. Say why it still helps under section 63 BSA.",
    points: [
      p("copy", "Issue", "The clip is a copy, not the recorder on which it was first stored", /copy|secondary|original|recorder/i),
      p("rule63", "Rule", "Section 63 BSA admits electronic records if its conditions and certificate are met", /63/i, /certificate/i),
      p("khotkar", "Rule", "Khotkar: the certificate is a condition precedent to admissibility, and oral evidence cannot replace it", /khotkar/i, /mandatory|condition precedent|must/i),
      p("bridge", "Application", "Khotkar interpreted 65B of the old Act; section 63 BSA carries the scheme forward", /65B/i),
      p("refusal", "Rule", "If the person refuses, the party can ask the court to order production", /refus/i, /court|order|appl|direct/i),
      p("stage", "Rule", "The certificate can be directed at any stage while the trial is still being heard", /any stage|stage|still|before the trial (ends|is over)|later/i),
      p("alternative", "Application", "Producing the original recorder through its owner removes the need for a certificate", /original|recorder|owner/i, /witness|produc/i),
      p("end", "Conclusion", "Inadmissible as it stands, but the defect can be cured", /inadmissible|not admissible/i, /cure|apply|direct|unless|until|can still/i),
    ],
  },
  {
    id: "statement", title: "The knife under the mango tree", topic: "Confession and discovery",
    facts: "In police custody, Nitin says: “I stabbed Omar with a knife and hid it under the mango tree behind my house.” Police dig there and find a bloodstained knife. There is no eyewitness.",
    ask: "How much of Nitin’s statement can be proved against him?",
    sources: ["BSA_2023_SEC_22", "BSA_2023_SEC_23"],
    trap: "Split the sentence. Not all of it leads to the discovery.",
    points: [
      p("police", "Rule", "Section 23(1): a confession to a police officer cannot be proved", /23/i, /police/i),
      p("custody", "Rule", "Section 23(2): nor can one made in custody unless in a Magistrate’s immediate presence", /custody/i, /magistrate/i),
      p("proviso", "Rule", "The proviso lets in information that distinctly relates to a fact discovered in consequence", /proviso|discover/i, /distinctly|relat|consequence/i),
      p("split", "Application", "“I hid it under the mango tree” led to the knife and can be proved", /hid|mango|tree/i),
      p("exclude", "Application", "“I stabbed Omar” is a confession that did not lead to the discovery, so it stays out", /stab/i, /exclud|inadmiss|not (?:be )?(?:prov|admiss)|cannot|out/i),
      p("fact", "Application", "The fact discovered includes the place and Nitin’s knowledge of it, not only the knife", /knowledge|place|where/i),
      p("weight", "Application", "Recovery alone does not prove the stabbing; other evidence must link the knife", /link|corroborat|alone|other evidence|blood|forensic|not enough|insufficient/i),
      p("end", "Conclusion", "Only the discovery part is admissible", /only/i, /admissib|prov/i),
    ],
  },
];

export const KINDS: readonly PointKind[] = ["Issue", "Rule", "Application", "Conclusion"];

/** Which marking points an answer seems to make, judged by its words alone. */
export function quickCheck(problem: Problem, answer: Readonly<Record<PointKind, string>>): Set<string> {
  const whole = KINDS.map((kind) => answer[kind]).join("\n");
  // Naming a rule isn't the same as raising the question, so an issue only counts where it's argued.
  const raised = `${answer.Issue}\n${answer.Application}`;
  return new Set(
    problem.points
      .filter((pt) => pt.signs.every((sign) => sign.test(pt.kind === "Issue" ? raised : whole)))
      .map((pt) => pt.id),
  );
}
