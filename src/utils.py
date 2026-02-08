import asyncio
import re
from difflib import SequenceMatcher
from typing import List

from pymorphy3 import MorphAnalyzer
from sentence_transformers import SentenceTransformer, util

from src.models import DoctorData

MORPH_ANALYZER = MorphAnalyzer()
SEMANTIC_MODEL = SentenceTransformer('sentence-transformers/paraphrase-multilingual-mpnet-base-v2')


def match_specializations(specialization1: str, specialization2: str) -> bool:
    specialization1 = specialization1.strip().lower()
    specialization2 = specialization2.strip().lower()

    if specialization1 in specialization2:
        return True

    match_ratio = SequenceMatcher(None, specialization1, specialization2).ratio()
    return match_ratio >= 0.75


def parse_experience(experience: str) -> int:
    numbers = re.findall(r'\d+', experience.lower().strip())
    return sum(map(int, numbers)) // len(numbers) if numbers else 0


def normalize_text(text: str) -> List[str]:
    words = re.findall(r'\w+', text.lower())
    return [MORPH_ANALYZER.parse(word)[0].normal_form for word in words]


async def encode_text_async(text: str):
    return await asyncio.to_thread(SEMANTIC_MODEL.encode, text.lower().strip(), normalize_embeddings=True)  # noqa


async def rank_doctors(doctors: List[DoctorData], problem_text: str) -> List[DoctorData]:
    problem_words = normalize_text(problem_text)
    problem_vector = await encode_text_async(problem_text)

    scored_doctors = []
    for doctor in doctors:
        doctor_text = ' '.join([
            doctor.expert_areas or '',
            doctor.specialization or ''
        ])

        doctor_words = normalize_text(doctor_text)
        doctor_vector = await encode_text_async(doctor_text)

        semantic_similarity_score = float(util.cos_sim(problem_vector, doctor_vector))
        basic_match_score = sum(0.1 for word in problem_words if word in doctor_words)

        experience_years = parse_experience(doctor.experience)
        experience_bonus = min(experience_years / 100.0, 0.1)

        reviews_bonus = 0.05 if doctor.reviews_link else 0.0
        publications_bonus = 0.05 if doctor.publications_link else 0.0

        total_score = semantic_similarity_score + basic_match_score + experience_bonus + reviews_bonus + publications_bonus
        scored_doctors.append((total_score, doctor))

    scored_doctors.sort(key=lambda item: item[0], reverse=True)
    return [doctor for _, doctor in scored_doctors]
