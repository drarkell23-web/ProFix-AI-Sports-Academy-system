import os
import json
import numpy as np
import uuid
import random
from flask import current_app

# --- CONFIGURATION ---
# Path to store the "vector embeddings" (Simulated as JSON)
VECTOR_DB_PATH = 'knowledge_base_vectors.json'

# --- SIMULATED EMBEDDINGS (Mock Data Structure) ---
# Each entry has a key, the original text, and a simulated high-dimensional vector.
SIMULATED_KNOWLEDGE_BASE = [
    {
        "id": "kb_cr_001",
        "text": "Advanced guide to cricket fast bowling biomechanics: hip-shoulder separation and front-foot bracing for maximum velocity and reduced lower back stress.",
        "tags": ["Cricket", "Bowling", "Biomechanics"],
        "embedding": np.random.rand(128).tolist()
    },
    {
        "id": "kb_ho_002",
        "text": "The 5-step breakdown of the flat hockey drag flick. Focus on low center of gravity and aggressive follow-through for trajectory control and power.",
        "tags": ["Hockey", "Flick", "Shooting"],
        "embedding": np.random.rand(128).tolist()
    },
    {
        "id": "kb_sy_003",
        "text": "Understanding Acute:Chronic Workload Ratio (ACWR). Use a 7:28 day metric to manage athlete load and prevent overuse injuries. ACWR above 1.5 indicates high risk.",
        "tags": ["SportsScience", "LoadManagement", "Injury"],
        "embedding": np.random.rand(128).tolist()
    }
]

# --- UTILITY: VECTOR DISTANCE CALCULATION ---

def cosine_similarity(vec_a: list, vec_b: list) -> float:
    """
    Calculates the cosine similarity between two vectors. 
    A higher score (closer to 1.0) means higher similarity.
    """
    a = np.array(vec_a)
    b = np.array(vec_b)
    
    # Cosine Similarity Formula: (A . B) / (||A|| * ||B||)
    dot_product = np.dot(a, b)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    
    if norm_a == 0 or norm_b == 0:
        return 0.0
        
    return dot_product / (norm_a * norm_b)

# --- CORE AI FUNCTION: KNOWLEDGE RETRIEVAL ---

def retrieve_knowledge_base_data(query: str, top_k: int = 2) -> dict:
    """
    Simulates encoding the query and searching the vector database for the most 
    semantically similar knowledge entry.
    
    Args:
        query: The coach's search phrase (e.g., "what is ACWR").
        top_k: The number of best matches to return.
        
    Returns:
        A dictionary containing the best matching snippet and its similarity score.
    """
    current_app.logger.info(f"Vector search initiated for query: '{query[:30]}...'")

    # 1. SIMULATE QUERY EMBEDDING
    # In a real system, this uses a model (like BERT or OpenAI's text-embedding) 
    # to convert the query into a high-dimensional vector.
    query_vector = np.random.rand(128).tolist()
    
    # Introduce bias based on keywords (to make the simulation useful)
    if 'drag flick' in query.lower() or 'hockey shot' in query.lower():
        # Inject similarity to hockey knowledge for testing
        query_vector = np.array(SIMULATED_KNOWLEDGE_BASE[1]['embedding']) + np.random.rand(128) * 0.1
        query_vector = query_vector.tolist()
    elif 'cricket bowling' in query.lower():
        query_vector = np.array(SIMULATED_KNOWLEDGE_BASE[0]['embedding']) + np.random.rand(128) * 0.1
        query_vector = query_vector.tolist()
    
    results = []

    # 2. ITERATE AND CALCULATE SIMILARITY
    for entry in SIMULATED_KNOWLEDGE_BASE:
        similarity = cosine_similarity(query_vector, entry['embedding'])
        results.append({
            "id": entry['id'],
            "text": entry['text'],
            "similarity_score": round(similarity, 4)
        })

    # 3. RANK AND RETURN
    
    # Sort by similarity score (descending)
    ranked_results = sorted(results, key=lambda x: x['similarity_score'], reverse=True)
    
    best_match = ranked_results[0]

    current_app.logger.info(f"Best vector match found (Score: {best_match['similarity_score']:.3f})")

    return {
        "status": "success",
        "snippet": best_match['text'],
        "score": best_match['similarity_score'],
        "all_matches": ranked_results[:top_k]
    }

# --- Utility to add new knowledge (Simulated Embedding Process) ---

def add_new_knowledge(text: str, tags: list):
    """
    Simulates creating a new embedding for a piece of knowledge and adding it to the store.
    """
    new_embedding = {
        "id": f"kb_auto_{str(uuid.uuid4())[:8]}",
        "text": text,
        "tags": tags,
        # Simulate creating a new vector
        "embedding": np.random.rand(128).tolist() 
    }
    SIMULATED_KNOWLEDGE_BASE.append(new_embedding)
    current_app.logger.info(f"New knowledge added (ID: {new_embedding['id']}). Simulation complete.")
    return new_embedding['id']