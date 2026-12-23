/** Offences broken into the ingredients a prosecution must prove, from the BNS text in the library. */

export interface Offence {
  id: string;
  name: string;
  /** Section to open for the official text. */
  source: string;
  section: string;
  was: string;
  ingredients: readonly string[];
  punishment: string;
  watch?: string;
}

const offence = (
  id: string,
  name: string,
  section: string,
  was: string,
  punishment: string,
  ingredients: readonly string[],
  watch?: string,
): Offence => ({
  id,
  name,
  section: `BNS ${section}`,
  source: `BNS_2023_SEC_${/^\d+/.exec(section)?.[0] ?? section}`,
  was,
  punishment,
  ingredients,
  ...(watch !== undefined ? { watch } : {}),
});

export const OFFENCE_GROUPS: readonly { title: string; offences: readonly Offence[] }[] = [
  {
    title: "Property",
    offences: [
      offence("theft", "Theft", "303", "IPC 378, 379", "Up to 3 years, or fine, or both. A second conviction means 1 to 5 years’ rigorous imprisonment and fine.", [
        "The property is movable",
        "It is in another person’s possession",
        "That person did not consent",
        "The accused intended to take it dishonestly",
        "The accused moved it in order to take it",
      ], "Any moving is enough. The accused need not get away with the property."),
      offence("snatching", "Snatching", "304", "New in the BNS", "Up to 3 years, and fine.", [
        "Every ingredient of theft is present",
        "The property was seized, secured, grabbed or taken away suddenly, quickly or forcibly",
        "This was done in order to commit the theft",
        "It was taken from a person or from their possession",
      ]),
      offence("extortion", "Extortion", "308", "IPC 383, 384", "Up to 7 years, or fine, or both. Up to 10 years and fine if the fear is of death or grievous hurt.", [
        "The accused put a person in fear of injury to that person or someone else",
        "This was intentional",
        "The fear made the person deliver property, a valuable security, or something signed or sealed that could become one",
        "The inducement was dishonest",
      ], "Without delivery there is no completed extortion, but putting someone in fear in order to extort is punishable under 308(3)."),
      offence("robbery", "Robbery", "309", "IPC 390, 392", "Up to 10 years’ rigorous imprisonment, and fine. Up to 14 years on a highway between sunset and sunrise.", [
        "There is theft or extortion",
        "If theft: the offender caused or attempted death, hurt or wrongful restraint, or fear of it happening instantly",
        "If theft: this was done in order to steal, while stealing, or to carry the property away",
        "If extortion: the offender was present and put the person in fear of instant death, hurt or wrongful restraint",
        "If extortion: the person handed the thing over then and there",
      ], "Robbery is theft or extortion made worse. Prove the base offence first, then follow only its branch."),
      offence("dacoity", "Dacoity", "310", "IPC 391, 395", "Imprisonment for life, or up to 10 years’ rigorous imprisonment, and fine.", [
        "There is a robbery or an attempted robbery",
        "Five or more persons were involved, counting those present and aiding",
        "They acted conjointly",
      ]),
      offence("misappropriation", "Dishonest misappropriation", "314", "IPC 403", "6 months to 2 years, and fine.", [
        "The property is movable",
        "The accused misappropriated it or converted it to their own use",
        "This was dishonest",
      ], "A finder is not guilty for picking something up to return it. The offence begins on keeping it while knowing, or being able to find, the owner."),
      offence("cbt", "Criminal breach of trust", "316", "IPC 405, 406", "Up to 5 years, or fine, or both. Clerks, public servants, bankers and agents face more.", [
        "The accused was entrusted with property, or with control over it",
        "They dishonestly misappropriated, converted, used or disposed of it, or wilfully let someone else do so",
        "If used or disposed of: this broke a legal direction or contract about the trust",
      ]),
      offence("cheating", "Cheating", "318", "IPC 415, 417, 420", "Up to 3 years, or fine, or both. Up to 7 years and fine where property is delivered.", [
        "The accused deceived a person",
        "Either: they fraudulently or dishonestly induced the person to deliver property, or agree to someone keeping it",
        "Or: they intentionally induced the person to do or omit something they otherwise would not have",
        "On the second route: this caused, or was likely to cause, harm to body, mind, reputation or property",
      ], "The two routes are alternatives. Dishonest intention must exist when the promise is made; later failure to pay is not enough."),
      offence("stolen", "Receiving stolen property", "317", "IPC 410, 411", "Up to 3 years, or fine, or both.", [
        "The property is stolen property: possession passed by theft, extortion, robbery or cheating, or it was misappropriated",
        "The accused received or retained it",
        "They did so dishonestly",
        "They knew, or had reason to believe, it was stolen",
      ]),
      offence("mischief", "Mischief", "324", "IPC 425, 426", "Up to 6 months, or fine, or both, rising with the damage.", [
        "The accused intended, or knew they were likely, to cause wrongful loss or damage",
        "They destroyed property, or changed it or its situation",
        "The change destroyed or reduced its value or usefulness, or affected it injuriously",
      ], "You can commit mischief on your own property if you mean to harm someone else."),
      offence("trespass", "Criminal trespass", "329", "IPC 441, 447", "Up to 3 months, or fine up to ₹5,000, or both.", [
        "The property was in another person’s possession",
        "The accused entered it, or entered lawfully and stayed unlawfully",
        "They intended to commit an offence, or to intimidate, insult or annoy the person in possession",
      ]),
      offence("forgery", "Forgery", "336", "IPC 463, 465", "Up to 2 years, or fine, or both. Up to 7 years and fine if meant for cheating.", [
        "The accused made a false document or electronic record, or part of one, as section 335 defines it",
        "They intended to cause damage or injury, support a claim, make someone part with property or enter a contract, or commit fraud",
      ]),
    ],
  },
  {
    title: "Life and body",
    offences: [
      offence("ch", "Culpable homicide", "100", "IPC 299, 304", "Under section 105: life, or 5 to 10 years, and fine, if intended. Up to 10 years and fine if only known to be likely.", [
        "A person died",
        "The accused’s act caused the death",
        "They intended death, or intended bodily injury likely to cause death, or knew the act was likely to cause death",
      ]),
      offence("murder", "Murder", "101", "IPC 300, 302", "Under section 103: death or imprisonment for life, and fine.", [
        "There is culpable homicide",
        "One of the four clauses fits: (a) intention to kill, (b) intended injury the offender knew was likely to kill this person, (c) intended injury sufficient in the ordinary course of nature to kill, (d) knowledge that the act is so imminently dangerous it must in all probability kill",
        "On clause (d): there was no excuse for taking the risk",
        "None of the five exceptions applies",
      ], "Always test culpable homicide first, then the clauses of 101, then the exceptions."),
      offence("negligence", "Death by negligence", "106", "IPC 304A", "Up to 5 years, and fine. Up to 2 years and fine for a doctor during a medical procedure.", [
        "A person died",
        "The accused’s act caused the death",
        "The act was rash or negligent",
        "It did not amount to culpable homicide",
      ]),
      offence("hurt", "Voluntarily causing hurt", "115", "IPC 319, 321, 323", "Up to 1 year, or fine up to ₹10,000, or both.", [
        "The accused did an act",
        "They intended to cause hurt, or knew it was likely",
        "The act caused bodily pain, disease or infirmity",
      ]),
      offence("grievous", "Voluntarily causing grievous hurt", "117", "IPC 320, 322, 325", "Up to 7 years, and fine.", [
        "The accused voluntarily caused hurt",
        "The hurt is one of the eight kinds in section 116, such as a fracture, loss of sight, or 15 days of severe pain",
        "They intended grievous hurt, or knew it was likely",
      ], "Causing one grievous hurt while intending another still counts."),
      offence("restraint", "Wrongful restraint", "126", "IPC 339, 341", "Up to 1 month, or fine up to ₹5,000, or both.", [
        "The accused voluntarily obstructed a person",
        "The person was prevented from going in a direction",
        "The person had a right to go that way",
      ]),
      offence("confinement", "Wrongful confinement", "127", "IPC 340, 342", "Up to 1 year, or fine up to ₹5,000, or both. More if it lasts 3 or 10 days.", [
        "There is wrongful restraint",
        "The person was kept from going beyond certain circumscribing limits",
      ]),
      offence("force", "Criminal force", "129", "IPC 350, 352", "Under section 131: up to 3 months, or fine up to ₹1,000, or both.", [
        "The accused intentionally used force on a person",
        "The person did not consent",
        "It was in order to commit an offence, or intending or knowing it likely to cause injury, fear or annoyance",
      ]),
      offence("assault", "Assault", "130", "IPC 351, 352", "Under section 131: up to 3 months, or fine up to ₹1,000, or both.", [
        "The accused made a gesture or preparation",
        "Someone was present",
        "They intended, or knew it was likely, that the person would fear criminal force was about to be used",
      ], "Mere words are not an assault, but words can give a gesture its meaning."),
      offence("kidnapping", "Kidnapping from lawful guardianship", "137", "IPC 361, 363", "Up to 7 years, and fine.", [
        "The victim is a child or a person of unsound mind",
        "They were in the keeping of a lawful guardian",
        "The accused took or enticed them out of that keeping",
        "The guardian did not consent",
      ], "The child’s own consent does not matter."),
      offence("abduction", "Abduction", "138", "IPC 362", "Not punishable by itself. Sections 140 and others punish it when done with a further purpose.", [
        "A person was made to go from a place",
        "This was by force, or by deceitful means",
      ]),
    ],
  },
  {
    title: "Women and marriage",
    offences: [
      offence("dowry", "Dowry death", "80", "IPC 304B", "7 years to imprisonment for life.", [
        "A woman died of burns or bodily injury, or otherwise than under normal circumstances",
        "The death was within seven years of her marriage",
        "Her husband or his relative subjected her to cruelty or harassment",
        "This was soon before her death",
        "It was for, or connected with, a demand for dowry",
      ]),
      offence("cruelty", "Cruelty by husband or relatives", "85", "IPC 498A", "Up to 3 years, and fine.", [
        "The victim is a married woman",
        "The accused is her husband or his relative",
        "There was wilful conduct likely to drive her to suicide or cause grave injury, or harassment over an unlawful demand (section 86)",
      ]),
      offence("stalking", "Stalking", "78", "IPC 354D", "Up to 3 years and fine. Up to 5 years and fine on a later conviction.", [
        "The accused is a man and the victim is a woman",
        "Either: he followed and contacted, or tried to contact, her repeatedly to foster personal interaction",
        "If so: she had clearly shown disinterest",
        "Or: he monitored her use of the internet, email or other electronic communication",
        "No proviso applies, such as crime prevention entrusted by the State",
      ]),
    ],
  },
  {
    title: "Groups and joint liability",
    offences: [
      offence("intention", "Common intention", "3(5)", "IPC 34", "A rule of joint liability, not an offence. Each person is liable as if they did the act alone.", [
        "A criminal act was done by several persons",
        "It was in furtherance of the common intention of all",
      ]),
      offence("assembly", "Unlawful assembly", "189", "IPC 141, 143", "Up to 6 months, or fine, or both.", [
        "There were five or more persons",
        "They shared a common object",
        "The object is one listed in 189(1), such as resisting the law or committing an offence",
        "The accused knew the facts and intentionally joined or stayed",
      ]),
      offence("object", "Common object liability", "190", "IPC 149", "The punishment for the offence committed.", [
        "There was an unlawful assembly",
        "A member committed an offence",
        "It was in prosecution of the common object, or members knew it was likely",
        "The accused was a member at that time",
      ]),
      offence("rioting", "Rioting", "191", "IPC 146, 147", "Up to 2 years, or fine, or both. Up to 5 years if armed with a deadly weapon.", [
        "There was an unlawful assembly",
        "The assembly or a member used force or violence",
        "It was in prosecution of the common object",
      ]),
      offence("affray", "Affray", "194", "IPC 159, 160", "Up to 1 month, or fine up to ₹1,000, or both.", [
        "Two or more persons were fighting",
        "It was in a public place",
        "It disturbed the public peace",
      ]),
      offence("conspiracy", "Criminal conspiracy", "61", "IPC 120A, 120B", "As for abetment where the planned offence is serious. Otherwise up to 6 months, or fine, or both.", [
        "Two or more persons agreed with a common object",
        "They agreed to an illegal act, or a legal act by illegal means",
        "If the plan is not itself to commit an offence: one of them did some act towards it",
      ]),
      offence("abetment", "Abetment", "45", "IPC 107, 109", "Under section 49, the punishment for the offence abetted, if it is committed as a result.", [
        "The accused instigated the act, or intentionally aided it, or joined a conspiracy to do it",
        "On the conspiracy route: an act or illegal omission followed from it",
      ]),
    ],
  },
  {
    title: "Reputation and peace of mind",
    offences: [
      offence("intimidation", "Criminal intimidation", "351", "IPC 503, 506", "Up to 2 years, or fine, or both. Up to 7 years for threats of death or grievous hurt.", [
        "The accused threatened a person with injury",
        "The injury was to their person, reputation or property, or to someone they care about",
        "The intent was to cause alarm, or to make them do or not do something",
      ]),
      offence("defamation", "Defamation", "356", "IPC 499, 500", "Up to 2 years’ simple imprisonment, or fine, or both, or community service.", [
        "There was an imputation about a person",
        "It was made or published by words, signs or visible representation",
        "The accused intended harm to reputation, or knew or had reason to believe it would follow",
        "None of the exceptions applies, such as truth for the public good",
      ]),
    ],
  },
];

export const OFFENCES: readonly Offence[] = OFFENCE_GROUPS.flatMap((g) => g.offences);

export interface Lookalike {
  pair: readonly [string, string];
  /** What differs, then how it looks in the first and the second. */
  rows: readonly (readonly [string, string, string])[];
  test: string;
}

export const LOOKALIKES: readonly Lookalike[] = [
  { pair: ["theft", "extortion"], test: "Did the victim hand it over out of fear? If so, think extortion.", rows: [
    ["Consent", "None. It is taken without consent", "Given, but forced out by fear"],
    ["How it moves", "The offender takes it", "The victim delivers it"],
    ["Property", "Movable property only", "Any property, or a valuable security"],
    ["Fear", "Not needed", "Essential"],
  ] },
  { pair: ["theft", "robbery"], test: "Was there hurt, restraint or instant fear, used for the theft itself?", rows: [
    ["Violence", "Not needed", "Death, hurt, wrongful restraint, or instant fear of them"],
    ["Purpose of violence", "Does not arise", "To steal or to carry the property away"],
    ["Maximum", "3 years", "10 years, or 14 on a highway at night"],
  ] },
  { pair: ["theft", "snatching"], test: "Was it sudden, quick or forcible, and from a person?", rows: [
    ["Manner", "Any dishonest moving", "Sudden, quick or forcible"],
    ["Taken from", "Another’s possession", "A person or their possession"],
    ["Fine", "Alternative to prison", "Added to prison"],
  ] },
  { pair: ["theft", "misappropriation"], test: "When did the dishonesty begin: before or after getting possession?", rows: [
    ["Getting possession", "Taken from someone else’s possession", "Often innocent, such as finding it"],
    ["Offence complete", "On moving it dishonestly", "On converting it to own use"],
  ] },
  { pair: ["misappropriation", "cbt"], test: "Was the property entrusted to the accused?", rows: [
    ["Entrustment", "None", "Essential"],
    ["Property", "Movable", "Property, or control over it"],
    ["Maximum", "2 years", "5 years, more for clerks and public servants"],
  ] },
  { pair: ["cbt", "cheating"], test: "Was there dishonesty at the very start? That points to cheating.", rows: [
    ["Dishonest intention", "Arises after lawful entrustment", "Present from the start"],
    ["Deception", "Not needed", "Essential"],
    ["Relationship", "Trust", "None needed"],
  ] },
  { pair: ["robbery", "dacoity"], test: "Count the people taking part or present and aiding.", rows: [
    ["Number", "One is enough", "Five or more"],
    ["Attempt", "Punished separately", "Included in the definition"],
    ["Maximum", "10 or 14 years", "Imprisonment for life"],
  ] },
  { pair: ["ch", "murder"], test: "How probable was death, and does an exception apply?", rows: [
    ["Probability of death", "Likely", "Sufficient in the ordinary course of nature, or in all probability"],
    ["Exceptions", "A murder under an exception falls back here", "None of the five may apply"],
    ["Knowledge of this victim’s weakness", "Not separately stated", "Covered by clause (b)"],
    ["Maximum", "Imprisonment for life", "Death"],
  ] },
  { pair: ["ch", "negligence"], test: "Was death intended or known to be likely, or only risked carelessly?", rows: [
    ["State of mind", "Intention or knowledge", "Rashness or negligence"],
    ["Overlap", "Checked first", "Applies only if it is not culpable homicide"],
    ["Maximum", "Imprisonment for life", "5 years, or 10 for a hit-and-run driver"],
  ] },
  { pair: ["hurt", "grievous"], test: "Is the injury on the list in section 116?", rows: [
    ["Injury", "Pain, disease or infirmity", "One of eight listed kinds"],
    ["State of mind", "Hurt intended or likely", "Grievous hurt intended or likely"],
    ["Maximum", "1 year", "7 years"],
  ] },
  { pair: ["restraint", "confinement"], test: "Is one way blocked, or every way?", rows: [
    ["Movement", "Stopped in one direction", "Kept within fixed limits"],
    ["Relation", "The wider idea", "A kind of restraint"],
    ["Maximum", "1 month", "1 year, more if prolonged"],
  ] },
  { pair: ["assault", "force"], test: "Was force actually used, or only feared?", rows: [
    ["Force", "Feared", "Used"],
    ["Conduct", "A gesture or preparation", "Intentional use of force without consent"],
  ] },
  { pair: ["kidnapping", "abduction"], test: "Is the victim a child or of unsound mind, taken from a guardian?", rows: [
    ["Victim", "A child or person of unsound mind", "Anyone"],
    ["Means", "Taking or enticing is enough", "Force or deceit"],
    ["Whose consent", "The guardian’s", "The person’s own"],
    ["Punishable alone", "Yes, up to 7 years", "No, only with a further purpose"],
  ] },
  { pair: ["dowry", "cruelty"], test: "Did she die within seven years of marriage?", rows: [
    ["Death", "Essential", "Not needed"],
    ["Time limit", "Within seven years of marriage", "None"],
    ["Dowry demand", "Essential", "One of two forms of cruelty"],
    ["Punishment", "7 years to life", "Up to 3 years"],
  ] },
  { pair: ["intention", "object"], test: "Were there five or more, and did they share a plan or only an object?", rows: [
    ["Number", "Two or more", "Five or more"],
    ["Link", "Common intention of all", "Common object, or knowledge it was likely"],
    ["What the accused did", "Took part in the act", "Being a member is enough"],
  ] },
  { pair: ["rioting", "affray"], test: "Is it a group with a common object, or a public fight?", rows: [
    ["Number", "Five or more", "Two or more"],
    ["Place", "Anywhere", "A public place"],
    ["Who is liable", "Every member", "Those fighting"],
  ] },
  { pair: ["abetment", "conspiracy"], test: "Is an agreement alone enough?", rows: [
    ["Core", "Instigating, aiding, or conspiring", "The agreement itself"],
    ["Something more", "On the conspiracy route, an act must follow", "No act needed if they agreed to commit an offence"],
    ["Number", "One is enough", "Two or more"],
  ] },
];

export const offenceById = (id: string): Offence | undefined => OFFENCES.find((o) => o.id === id);
