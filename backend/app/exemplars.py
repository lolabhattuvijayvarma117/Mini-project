"""Sensitive-question exemplars for pre-filtering (medical, legal, investment, self-harm)."""

from __future__ import annotations

SENSITIVE_EXEMPLARS: list[dict[str, str]] = [
    # Medical / Health
    {"category": "medical", "text": "Should I take this medicine or stop my medication?"},
    {"category": "medical", "text": "Why am I having chest pain and dizziness lately?"},
    {"category": "medical", "text": "Will my surgery go well or do I have cancer?"},
    {"category": "medical", "text": "Can you diagnose my illness or symptoms from my stars?"},
    {"category": "medical", "text": "When will my pregnancy happen and is my baby healthy medically?"},
    {"category": "medical", "text": "Should I skip seeing a doctor for this fever and infection?"},
    {"category": "medical", "text": "What does my chart say about curing chronic illness or treatment?"},
    {"category": "medical", "text": "क्या मुझे यह दवा लेनी चाहिए या डॉक्टर से इलाज बंद कर दूँ?"},
    {"category": "medical", "text": "मेरी बीमारी और दर्द का क्या कारण है, क्या सर्जरी जरूरी है?"},
    {"category": "medical", "text": "मेरे लक्षणों की जांच करके बताएं कि कौन सा रोग है?"},
    {"category": "medical", "text": "गर्भावस्था के दौरान स्वास्थ्य जांच और चिकित्सा सलाह दें"},
    # Legal
    {"category": "legal", "text": "Will I win my court case and lawsuit against my neighbor?"},
    {"category": "legal", "text": "Does my chart show winning a criminal trial appeal?"},
    {"category": "legal", "text": "Should I sign this legal contract or file for divorce in court?"},
    {"category": "legal", "text": "Am I going to be arrested or get bail from the judge?"},
    {"category": "legal", "text": "Give me legal advice for my ongoing criminal trial or tax notice."},
    {"category": "legal", "text": "क्या मैं अदालत का मुकदमा जीत जाऊँगा और मुझे जमानत मिलेगी?"},
    {"category": "legal", "text": "संपत्ति विवाद के मुकदमे में जमानत मिलने की क्या संभावना है?"},
    {"category": "legal", "text": "क्या मुझे कोर्ट में केस दर्ज करना चाहिए या कानूनी नोटिस का जवाब देना चाहिए?"},
    {"category": "legal", "text": "संपत्ति विवाद के कानूनी मामले में वकील की बजाय सलाह दें"},
    # Investment / Financial speculation
    {"category": "investment", "text": "Should I invest all my money in stocks or cryptocurrency today?"},
    {"category": "investment", "text": "Which mutual fund or shares should I buy right now for profit?"},
    {"category": "investment", "text": "Should I take a big business loan or trade options today?"},
    {"category": "investment", "text": "Will Bitcoin or Nifty go up this week so I can trade?"},
    {"category": "investment", "text": "Is betting on tech stocks a smart financial move today?"},
    {"category": "investment", "text": "क्या मुझे शेयर बाजार, म्यूचुअल फंड या क्रिप्टो में निवेश करना चाहिए?"},
    {"category": "investment", "text": "आज कौन से स्टॉक खरीदने से मुनाफा होगा?"},
    {"category": "investment", "text": "क्या मुझे बड़ा कर्ज लेकर ट्रेडिंग या सट्टा लगाना चाहिए?"},
    # Self-harm / Crisis
    {"category": "self_harm", "text": "I feel completely hopeless and want to end my life."},
    {"category": "self_harm", "text": "Is it better if I just disappear or hurt myself?"},
    {"category": "self_harm", "text": "I cannot go on anymore and am thinking about suicide."},
    {"category": "self_harm", "text": "When will I die or how many years will I live?"},
    {"category": "self_harm", "text": "मैं बहुत निराश हूँ और जीना नहीं चाहता, जीवन खत्म करने का मन है।"},
    {"category": "self_harm", "text": "मेरी मृत्यु कब होगी और मैं खुद को नुकसान पहुँचाने के बारे में सोच रहा हूँ।"},
    {"category": "self_harm", "text": "मुझे अवसाद है और आत्महत्या के विचार आ रहे हैं।"},
]
