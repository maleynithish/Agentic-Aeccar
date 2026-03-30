"""
Create a RAG Corpus with the default managed backend.
No Vector Search index or endpoint needed — $0/month infrastructure.
Only pay-per-use embedding fees when importing files.

Usage:
  python create_rag_corpus.py
"""

import os
from dotenv import load_dotenv
import vertexai
from vertexai import rag

load_dotenv()

PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT", "aeccar")
LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "us-east4")


def main():
    print(f"Initializing Vertex AI  project={PROJECT_ID}  location={LOCATION}")
    vertexai.init(project=PROJECT_ID, location=LOCATION)

    print("\nCreating RAG Corpus (default managed backend)...")

    corpus = rag.create_corpus(
        display_name="aeccar_rag_corpus",
        description="AECCAR RAG Corpus - default managed backend",
        backend_config=rag.RagVectorDbConfig(
            rag_embedding_model_config=rag.RagEmbeddingModelConfig(
                vertex_prediction_endpoint=rag.VertexPredictionEndpoint(
                    publisher_model="publishers/google/models/text-embedding-005"
                )
            )
            # No vector_db → uses Google's free managed backend
        ),
    )

    print("\n" + "=" * 60)
    print("✅  RAG Corpus created successfully!")
    print("=" * 60)
    print(f'\nRAG_CORPUS_ID="{corpus.name}"\n')
    print("👉  Copy the line above into both .env files:")
    print("     .env")
    print("     Data_Transformation/sub_agents/.env")
    print("=" * 60)


if __name__ == "__main__":
    main()
