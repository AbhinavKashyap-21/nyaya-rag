"""Student and courtroom terms, translated into the words the codes use.

The 2023 codes never say "hearsay", "anticipatory bail" or "insanity", so a search for those words
finds nothing useful. Each entry adds the statutory wording to the query. It never adds a section
number, so the search still has to find the provision.
"""

from __future__ import annotations

import re

_TERMS: tuple[tuple[str, str], ...] = (
    # General principles and defences
    (r"insan\w*|mental(?:ly)? ill\w*|unsound mind|mcnaghten|m'naghten", "act of a person of unsound mind incapable of knowing the nature of the act"),
    (r"self[- ]?defen[cs]e|defend(?:ing)? (?:my|him|her|one|them)sel\w+", "right of private defence of the body and of property"),
    (r"drunk\w*|intoxicat\w*", "act of a person incapable of judgment by reason of intoxication"),
    (r"doli incapax|infancy|(?:child|kid|minor) (?:be |is )?(?:guilty|liable|criminally)", "act of a child under seven years of age, or above seven and under twelve of immature understanding"),
    (r"mistake of (?:fact|law)", "act done by a person bound, or by mistake of fact believing himself bound or justified by law"),
    (r"pure accident|by accident|accidental\w*", "accident in doing a lawful act"),
    (r"necessity", "act likely to cause harm, but done without criminal intent, and to prevent other harm"),
    (r"duress|coerc\w+ into|forced to commit", "act to which a person is compelled by threats"),
    (r"trivial|de minimis", "act causing slight harm"),
    (r"abet\w*|instigat\w*|egg(?:ed|ing) on|accomplice", "abetment of a thing, abettor, instigates, intentionally aids"),
    (r"conspir\w*|plot(?:ted|ting)?", "criminal conspiracy, agree to do an illegal act"),
    (r"common intention", "criminal act done by several persons in furtherance of common intention"),
    (r"community service|kinds? of (?:sentence|punishment)|types? of punishment", "punishments to which offenders are liable, death, imprisonment for life, forfeiture of property, fine, community service"),
    (r"solitary", "solitary confinement"),
    (r"attempt(?:ed|ing|s)?", "attempting to commit offences"),
    # Offences against the body
    (r"honou?r killing|mob lynch\w*|lynch\w*", "murder by a group of five or more persons on the ground of race, caste or community"),
    (r"hit[- ]and[- ]run|rash(?:ly)? driv\w*|negligent(?:ly)? driv\w*|medical negligence|death by negligence", "causing death by negligence, rash and negligent driving of vehicle, escapes without reporting to police officer or Magistrate"),
    (r"attempt(?:ed)? (?:to )?murder|tried to kill", "attempt to murder"),
    (r"attempt(?:ed)? suicide|suicid\w*", "abetment of suicide, attempt to commit suicide"),
    (r"gang(?:ster)?s?|mafia|syndicate", "organised crime, petty organised crime, gang"),
    (r"terror\w*", "terrorist act"),
    (r"miscarr\w*|abort\w*|foetus|fetus|unborn", "causing miscarriage, woman with child, death of quick unborn child"),
    (r"acid", "voluntarily causing grievous hurt by use of acid"),
    (r"beat(?:en|ing)?(?: up)?|punch\w*|slap\w*|assault\w*|physical(?:ly)? attack\w*", "voluntarily causing hurt, assault, criminal force"),
    (r"broke(?:n)? (?:his|her|my|their|a|an|the)?\s?\w+|fractur\w*|serious injur\w*", "grievous hurt, fracture or dislocation of a bone or tooth"),
    (r"lock(?:ed)? (?:up|in|inside)|confin\w*|held captive", "wrongful confinement"),
    (r"block(?:ed|ing)? (?:my|his|her|the|their|a) (?:way|path|road)", "wrongful restraint"),
    (r"kidnap\w*|ransom", "kidnapping, abduction, kidnapping for ransom"),
    (r"traffick\w*", "trafficking of person, exploitation"),
    (r"beg(?:ging|gar)", "kidnapping or maiming a child for purposes of begging"),
    (r"child to (?:steal|commit)|uses? (?:a |his |her )?(?:child|kid|minor)\w*", "hiring, employing or engaging a child to commit an offence"),
    (r"(?:taking|took|takes?|lur\w+) (?:a |the )?(?:minor|child|girl|boy)", "kidnapping from lawful guardianship, takes or entices any child out of the keeping of the lawful guardian"),
    # Offences against women and marriage
    (r"(?:name|identity|identif\w+) (?:of )?(?:the |a )?(?:rape )?(?:victim|survivor)|(?:rape )?victim'?s? (?:name|identity)", "disclosure of identity of the victim of certain offences, prints or publishes the name"),
    (r"rap(?:e|ed|ist)|sexual assault", "rape, sexual intercourse against her will without her consent"),
    (r"gang ?rape", "gang rape by one or more persons constituting a group"),
    (r"molest\w*|grop\w*|outrag\w+", "assault or use of criminal force to woman with intent to outrage her modesty"),
    (r"eve[- ]?teas\w*|catcall\w*|lewd|obscene gesture\w*", "word, gesture or act intended to insult the modesty of a woman"),
    (r"stalk\w*|keeps? (?:following|messaging)", "stalking, follows a woman and contacts despite clear indication of disinterest"),
    (r"voyeur\w*|hidden camera|spy ?cam\w*|secretly film\w*|private (?:photo|video|picture)s?", "voyeurism, captures the image of a woman engaging in a private act"),
    (r"promis\w+ (?:to marry|of marriage)|false promise", "sexual intercourse by employing deceitful means, promise to marry"),
    (r"dowry", "dowry death, cruelty by husband or relative of husband, demand for dowry"),
    (r"domestic (?:violence|abuse|cruelty)|in-?laws|husband (?:beats|hits|harass\w*|torture\w*)", "husband or relative of husband subjecting woman to cruelty"),
    (r"bigam\w*|second (?:marriage|wife|husband)|marr(?:y|ied|ying) again", "marrying again during lifetime of husband or wife"),
    # Property and documents
    (r"steal\w*|stole\w*|thief|thieves|shoplift\w*|pickpocket\w*|theft", "theft, dishonestly takes movable property out of possession"),
    (r"chain|snatch\w*|grab(?:s|bed)?", "snatching, suddenly or forcibly seizes movable property"),
    (r"blackmail\w*|extort\w*|threaten\w* .{0,40}(?:pay|money)", "extortion, puts person in fear of injury and dishonestly induces delivery of property"),
    (r"robb\w*|mugg\w*|knife ?point|gun ?point", "robbery, theft or extortion with fear of instant death or hurt"),
    (r"dacoit\w*", "dacoity, five or more persons conjointly commit robbery"),
    (r"embezzl\w*|misappropriat\w*|siphon\w*|breach of trust|entrust\w*", "criminal breach of trust, entrusted with property, dishonest misappropriation"),
    (r"found (?:a|an|the|some) .{0,40}(?:kept|spent|keep|wallet|purse|ring|phone|money|owner)|finder", "dishonest misappropriation of property, finder of goods converts to own use"),
    (r"scam\w*|con(?:ned|man)|fraud\w*|cheat\w*|dup(?:e|ed)|swindl\w*|ponzi|never existed|fake (?:job|investment|product)", "cheating, by deceiving fraudulently or dishonestly induces person to deliver property"),
    (r"impersonat\w*|pretend\w* to be", "cheating by personation"),
    (r"fence|stolen (?:goods|property|phone|bike|car)", "dishonestly receiving stolen property"),
    (r"scratch\w*|deface\w*|vandal\w*|smash\w*|damag\w+ (?:to )?(?:property|car|shop|bus)|arson", "mischief, destruction of property"),
    (r"trespass\w*|break(?:ing)?[- ]?in\w*|broke into|burglar\w*|squat\w*", "criminal trespass, house-trespass, house-breaking"),
    (r"forg\w*|fake (?:document|signature|certificate|id)\w*", "forgery, making a false document"),
    (r"counterfeit\w*|fake (?:currency|notes?|money)", "counterfeiting coin, currency-notes or bank-notes"),
    # Public order, justice, reputation
    (r"sedition|against the (?:nation|state|country)", "act endangering sovereignty, unity and integrity of India"),
    (r"riot\w*|mob\b|unlawful assembl\w*", "unlawful assembly, common object, rioting"),
    (r"fight(?:ing)? in public|street fight|brawl\w*", "affray, fighting in a public place disturb the public peace"),
    (r"hate speech|communal|religio\w+", "promoting enmity between groups on ground of religion, outrage religious feelings"),
    (r"defam\w*|slander\w*|libel\w*|reputation", "defamation, imputation harming reputation"),
    (r"threat\w*", "criminal intimidation, threatens another with injury"),
    (r"fake news|rumou?rs?", "statements conducing to public mischief, false information"),
    (r"brib\w*", "bribery, undue influence, gratification"),
    (r"perjur\w*|ly(?:ing|ied) (?:in|to) (?:the )?court|lied (?:in|to) (?:the )?court|false testimony", "giving false evidence in a judicial proceeding"),
    (r"tamper\w*|destroy\w* evidence|hid(?:e|ing)? (?:the )?(?:body|evidence|weapon)", "causing disappearance of evidence of offence, fabricating false evidence"),
    (r"harbou?r\w*|shelter\w*|hiding (?:a |an |the )?(?:criminal|accused|offender|fugitive)", "harbouring offender"),
    (r"refus\w* to (?:register|record|lodge|file)", "public servant disobeying direction under law, fails to record information; officer in charge of police station refuses to record information"),
    (r"false (?:case|complaint|fir)\b", "false charge of offence made with intent to injure"),
    (r"obstruct\w* .{0,25}(?:police|officer|official)|public servant", "obstructing public servant in discharge of public functions"),
    # Criminal procedure
    (r"zero firs?|any police station|regardless of where|outside .{0,12}jurisdiction", "information in cognizable cases irrespective of the area where the offence is committed"),
    (r"firs?|first information reports?", "information in cognizable cases given to officer in charge of a police station"),
    (r"e-?firs?", "information given by electronic communication, signed within three days"),
    (r"ncr|non-?cognizable", "information as to non-cognizable cases"),
    (r"preliminary enquiry|preliminary inquiry", "preliminary enquiry to ascertain whether there exists a prima facie case"),
    (r"quash\w*|inherent powers?", "saving of inherent powers of High Court, prevent abuse of the process of any Court"),
    (r"anticipatory|pre-?arrest bail|before (?:being )?arrest(?:ed)?", "direction for grant of bail to person apprehending arrest"),
    (r"default bail|statutory bail|(?:60|90|sixty|ninety)[- ]days?|remand|police custody|judicial custody", "procedure when investigation cannot be completed in twenty-four hours, detention in custody, ninety days, sixty days, released on bail"),
    (r"(?:regular )?bail|bailable", "bail, bailable offence, non-bailable offence, released on bail"),
    (r"undertrial\w*", "maximum period for which undertrial prisoner can be detained"),
    (r"suret(?:y|ies)|bail bond|jump\w* bail|abscond\w*", "bond of accused and sureties, forfeiture of bond, proclamation for person absconding"),
    (r"handcuff\w*", "arrest how made, police officer may use handcuff"),
    (r"without (?:a )?warrant|arnesh kumar|notice (?:to appear|of appearance)", "when police may arrest without warrant, notice of appearance"),
    (r"private person|citizen'?s arrest", "arrest by private person"),
    (r"grounds of arrest|rights? (?:of|on) (?:an? )?(?:arrest\w*|accused)|inform\w* .{0,20}(?:family|relative)", "person arrested to be informed of grounds of arrest, inform relative or friend about arrest"),
    (r"(?:24|twenty[- ]four)[- ]hours?|produced before", "person arrested not to be detained more than twenty-four hours, taken before Magistrate"),
    (r"charge ?-?sheet\w*|final report|closure report", "report of police officer on completion of investigation"),
    (r"summon(?:ed|ing)? (?:an? )?(?:additional|new)|add\w* (?:an? )?(?:additional |new |another )?accused|not charge-?sheeted", "power to proceed against other persons appearing to be guilty of offence"),
    (r"private complaint|complaint to (?:a |the )?magistrate", "examination of complainant, complaint to Magistrate"),
    (r"discharg\w*", "discharge, no sufficient ground for proceeding against the accused"),
    (r"fram\w+ (?:of )?(?:the )?charge", "framing of charge"),
    (r"sessions (?:court|trial|judge)", "trial before a Court of Session"),
    (r"summary trial", "power to try summarily"),
    (r"plea[- ]bargain\w*", "application for plea bargaining, mutually satisfactory disposition"),
    (r"compound\w*|settle\w*|compromise\w*|withdraw (?:the |a |my )?(?:case|complaint)", "compounding of offences, withdrawal of complaint"),
    (r"double jeopardy|tried twice|autrefois|same offence twice", "person once convicted or acquitted not to be tried for same offence"),
    (r"in absentia|trial .{0,20}absen\w+", "inquiry, trial or judgment in absentia of proclaimed offender"),
    (r"maintenance|alimony|support (?:his|her|my|their) (?:wife|parents?|child\w*)", "order for maintenance of wives, children and parents"),
    (r"statement (?:to|before) (?:the )?police", "examination of witnesses by police, statements to police"),
    (r"statement (?:to|before) (?:a |the )?magistrate|record\w* (?:a )?confession", "recording of confessions and statements by Magistrate"),
    (r"statement of (?:the )?accused|accused .{0,25}explain", "power to examine accused, personally to explain circumstances"),
    (r"search warrant|raid\w*|video(?:graph\w*| record\w*)|seiz\w*", "search and seizure, recording of search and seizure through audio-video electronic means"),
    (r"post-?mortem|autopsy|inquest|unnatural death", "police to enquire and report on suicide, unnatural death, examination of body"),
    (r"forensic\w*|crime scene", "forensic expert to visit the crime scene"),
    (r"medical examination", "examination of person by medical practitioner"),
    (r"curfew|prohibitory order|gather\w* ban\w*", "power to issue order in urgent cases of nuisance or apprehended danger"),
    (r"nuisance", "public nuisance, conditional order for removal of nuisance"),
    (r"keep(?:ing)? the peace|preventive (?:arrest|action|detention)", "security for keeping the peace, arrest to prevent commission of cognizable offences"),
    (r"mercy|pardon\w*|clemency", "mercy petition, tender of pardon, suspend or remit sentences"),
    (r"approver|turn\w* (?:state|king)'?s evidence", "tender of pardon to accomplice"),
    (r"commut\w*|remission|remit\w*", "power to suspend, remit or commute sentences"),
    (r"probation", "release on probation of good conduct or after admonition"),
    (r"appeal\w*", "appeals from convictions, appeal in case of acquittal"),
    (r"revision\w*", "powers of revision, calling for records"),
    (r"transfer\w* .{0,25}(?:case|trial)", "power to transfer cases and appeals"),
    (r"legal aid|free lawyer|afford (?:a )?lawyer", "legal aid to accused at State expense"),
    (r"limitation|time[- ]bar\w*|too late to prosecute", "bar to taking cognizance after lapse of the period of limitation"),
    (r"sanction\w*", "prosecution of Judges and public servants, previous sanction of the Government"),
    (r"victim compensation|compensat\w* .{0,25}victim|victim .{0,25}compensat\w*", "victim compensation scheme, treatment of victims"),
    # Evidence
    (r"hearsay|heard (?:it )?from someone", "oral evidence to be direct, evidence of a witness who says he saw it, heard it"),
    (r"res gestae|same transaction", "relevancy of facts forming part of same transaction"),
    (r"dying declaration\w*|statement .{0,30}before (?:he|she|they|dying|death)", "statements by person who is dead as to cause of his death"),
    (r"confess\w*", "confession, confession to police officer, confession caused by inducement, threat, coercion or promise"),
    (r"discover\w* .{0,40}(?:weapon|police|custody|information)|led (?:the )?police to|recover\w*", "how much of information received from accused in custody of police may be proved, fact deposed to as discovered"),
    (r"admission\w*", "admission defined, statement suggesting inference as to fact in issue"),
    (r"alibi", "when facts not otherwise relevant become relevant, inconsistent with fact in issue"),
    (r"motive", "motive, preparation and previous or subsequent conduct"),
    (r"identification parade|t\.?i\.? parade|identify the accused", "facts necessary to explain or introduce fact in issue, identity of person; identification of person arrested"),
    (r"expert\w*|handwriting|fingerprint\w*", "opinions of experts, science, handwriting, finger impressions"),
    (r"character", "character evidence, previous good character, previous bad character not relevant"),
    (r"cctv|whats ?app|e-?mails?|electronic (?:evidence|record)s?|phone record\w*|call record\w*|screenshot\w*|hard ?dis[ck]|pen ?drive|\bcd\b|digital", "admissibility of electronic records, certificate, computer or communication device"),
    (r"(?:photo)?cop(?:y|ies)|secondary evidence", "secondary evidence, cases in which secondary evidence relating to documents may be given"),
    (r"primary evidence|original document", "primary evidence, document itself produced for inspection"),
    (r"judicial notice", "facts judicially noticeable need not be proved"),
    (r"burden (?:of proof)?|who (?:has|must) (?:to )?prove", "burden of proof, burden of proving"),
    (r"seven years|7 years|missing person|presum\w* dead", "burden of proving that person is alive who has not been heard of for seven years"),
    (r"presumption of legitimacy|paternity|legitima\w*", "birth during marriage, conclusive proof of legitimacy"),
    (r"presum\w*", "presumption, Court may presume, Court shall presume"),
    (r"estoppel", "estoppel"),
    (r"privilege\w*|lawyer[- ]client|attorney|advocate .{0,25}(?:reveal|disclos|tell)\w*|told (?:my|his|her|their) lawyer", "professional communications, advocate not permitted to disclose"),
    (r"(?:husband|wife|spouse) .{0,30}(?:testify|told|disclos\w*|reveal|secret)|marital communication", "communications during marriage, competency of husband and wife as witnesses"),
    (r"(?:one|single|sole|how many) (?:eye ?)?witness\w*|number of witnesses", "number of witnesses, no particular number of witnesses required for proof of any fact"),
    (r"child witness|child (?:testify|give evidence)|who (?:can|may) testify", "who may testify, tender years, competent witness"),
    (r"(?:deaf|dumb|mute|cannot speak)", "witness unable to communicate verbally"),
    (r"leading question\w*", "leading questions"),
    (r"hostile", "question by party to his own witness"),
    (r"cross[- ]?examin\w*", "cross-examination, order of examinations"),
    (r"credib\w*|credit of|impeach\w*", "impeaching credit of witness"),
    (r"refresh\w*|look at notes", "refreshing memory"),
    (r"corroborat\w*", "corroboration, accomplice, former statements of witness may be proved to corroborate"),
    (r"conspirator\w*", "things said or done by conspirator in reference to common design"),
    (r"co-?accused", "consideration of proved confession affecting person making it and others jointly under trial"),
)

_COMPILED = tuple(
    (re.compile(rf"\b(?:{pattern})(?!\w)", re.IGNORECASE), wording) for pattern, wording in _TERMS
)
_MAX_MATCHES = 3


def expand_query(query: str) -> str:
    """Returns the statutory wording for the lay terms in a query, or an empty string.

    Only the three most specific matches are used. More would drown the question itself.
    """
    matches: list[tuple[int, str]] = []
    for pattern, wording in _COMPILED:
        found = pattern.search(query)
        if found is not None:
            matches.append((len(found.group(0)), wording))
    matches.sort(key=lambda item: -item[0])
    return "; ".join(dict.fromkeys(wording for _, wording in matches[:_MAX_MATCHES]))
