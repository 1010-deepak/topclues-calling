"""Single source of truth for TopClues Solutions knowledge used by the AI calling agent."""

from typing import Any

COMPANY = {
    "name": "TopClues Solutions",
    "registered_on": "15 April 2015",
    "positioning": "Result-driven marketing agency with a strong presence across Gujarat and an expanding PAN-India footprint.",
    "mission": "Build distinctive brand identities, shape powerful narratives, and drive sustainable growth.",
    "stats": {
        "clients_served": "100+",
        "team_members": "30+",
        "founded": "2015 (10+ years of marketing excellence)",
        "footprint": "PAN-India (strong presence across Gujarat and expanding nationally)",
    },
    "highlights": [
        "Served 100+ clients",
        "Team of 30+ creative and strategic professionals",
        "Expertise in inbound and outbound marketing",
        "Uses innovation, data-driven insights, and advanced tools",
    ],
    "industries": ["Tourism", "Healthcare", "Education", "E-commerce", "Hospitality"],
    "achievements": [
        "Showcased at GPBS Business Expo — Surat 2022, Rajkot 2024",
        "Designed the official logo for the Health Department of Punjab",
        "Managed social media for Vibrant Gujarat Regional Conference 2026 (Department of Fisheries)",
        "Honored in 2025 by Shri Mihir Patel (Collector of Banaskantha) for social media work during Bhadarvi Poonam Mela 2025",
    ],
}

PLANS: dict[str, dict[str, Any]] = {
    "Plan A": {
        "name": "Starter Dose",
        "tagline": "Essential social presence & Meta ads reach for doctors.",
        "deliverables": [
            "10 Creative Posts",
            "1 Animated Reel with Voiceover",
            "Regular posting on all social media handles",
            "Meta Ads for Reach",
            "PPC Budget excluded",
        ],
        "price": "₹10,000 + GST per month",
        "bonus": "15% OFF with 6-month advance payment",
    },
    "Plan B": {
        "name": "Growth Dose",
        "tagline": "High-converting ad setup & performance management.",
        "badge": "Most Popular",
        "deliverables": [
            "Lead Capturing Ad Campaign Setup",
            "Ad Creation & Management",
            "5 Creative Ad Posts",
            "Result Tracking & Optimization",
            "PPC Budget excluded",
        ],
        "price": "₹10,000 + GST per month",
        "bonus": "15% OFF with 6-month advance payment",
    },
    "Plan C": {
        "name": "Digital Surgery",
        "tagline": "Complete web ecosystem, analytics & Google Business setup.",
        "deliverables": [
            "Fully Functional Responsive Basic Website",
            "Online Appointment Booking",
            "Google Business Profile Setup",
            "Google Analytics Setup",
            "Facebook Pixel Setup",
        ],
        "note": "Domain & Hosting excluded",
        "price": "₹30,000 + GST (one-time investment)",
    },
    "Plan D": {
        "name": "Premium Visibility",
        "tagline": "Full video shooting, animated reels & premium posts.",
        "deliverables": [
            "4 Creative Posts/month",
            "1 Animated Reel with Voiceover",
            "2 Videos (Shooting, Editing & Posting)",
            "Regular posting on all social media handles",
        ],
        "price": "₹15,000 + GST per month",
        "bonus": "Get 1 extra professionally shot & edited video every month with 6-month advance payment",
    },
}

TERMS = [
    "All content and creative materials are developed in accordance with the Drugs and Magic Remedies Act, 1954.",
    "Third-party payments are excluded.",
    "White-label content is excluded.",
    "One-month prior notice required for termination.",
    "Additional content creation is chargeable with prior approval.",
    "Advance payment and work order are mandatory.",
    "One free revision after design/video delivery.",
    "Minimum four videos are completed in one shoot and considered final.",
    "Reshoots or additional changes may incur extra charges.",
    "Package is non-exclusive, but the same content/designs won't be reused for the same specialization.",
]


def build_knowledge_block() -> str:
    """Render compact, accurate plan/company knowledge for voice agent prompts."""
    plan_lines: list[str] = []
    for key, plan in PLANS.items():
        deliverables = "; ".join(plan["deliverables"])
        line = f"- {key} — {plan['name']} ({plan['tagline']}) Price: {plan['price']}. Includes: {deliverables}."
        if plan.get("note"):
            line += f" Note: {plan['note']}."
        if plan.get("bonus"):
            line += f" Bonus: {plan['bonus']}."
        if plan.get("badge"):
            line = line.replace(f"- {key}", f"- {key} [{plan['badge']}]", 1)
        plan_lines.append(line)

    terms_lines = "\n".join(f"- {t}" for t in TERMS)
    achievements = "\n".join(f"- {a}" for a in COMPANY["achievements"])
    highlights = "\n".join(f"- {h}" for h in COMPANY["highlights"])

    return (
        f"COMPANY FACTS ({COMPANY['name']}):\n"
        f"- Registered {COMPANY['registered_on']}; {COMPANY['positioning']}\n"
        f"- {COMPANY['stats']['clients_served']} clients served; {COMPANY['stats']['team_members']} team members; "
        f"{COMPANY['stats']['founded']}; {COMPANY['stats']['footprint']}\n"
        f"- Industries: {', '.join(COMPANY['industries'])}\n"
        f"- Mission: {COMPANY['mission']}\n"
        f"- Highlights:\n{highlights}\n"
        f"- Achievements:\n{achievements}\n\n"
        f"PLANS FOR DOCTORS (all prices exclude GST; PPC/ad spend is extra unless stated):\n"
        + "\n".join(plan_lines)
        + "\n\nTERMS & CONDITIONS:\n"
        + terms_lines
        + "\n\nSOCIAL PROOF RULES:\n"
        "- You may mention: 100+ clients served, 30+ team members, 10+ years since 2015, GPBS Expo showcases, "
        "Punjab Health Department logo, Vibrant Gujarat 2026 social media, and the 2025 Banaskantha Collector honor.\n"
        "- Do NOT invent client names, testimonials, guarantees of patient flow, or medical/clinical claims. "
        "If asked for testimonials, say the team will share verified case studies and references on WhatsApp. "
        "All healthcare marketing follows the Drugs and Magic Remedies Act, 1954."
    )
