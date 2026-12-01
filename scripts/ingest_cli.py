import asyncio
import logging
import os
import argparse
import sys

from src.infrastructure.config.settings import settings
from src.infrastructure.database.mongodb.connection import (
    connect_to_mongo,
    close_mongo_connection,
    db_context
)
from src.bootstrap import build_container
from src.domain.value_objects.subject import Subject


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Ingere um PDF na biblioteca pessoal de uma conta AcodeAI.")
    parser.add_argument("pdf_path")
    parser.add_argument("subject")
    parser.add_argument("title")
    parser.add_argument("--email", required=True, help="E-mail da conta proprietária do material.")
    args = parser.parse_args()
    pdf_path, raw_subject, title = args.pdf_path, args.subject, args.title

    # Normaliza a matéria informada contra o enum Subject, para manter o
    # valor gravado consistente com o filtro usado na busca do chat.
    subject_enum = Subject.from_string(raw_subject)
    subject = subject_enum.value
    if subject_enum is Subject.GERAL and raw_subject.strip().lower() != "geral":
        print(f"⚠️  Matéria '{raw_subject}' não reconhecida, usando 'Geral'.")

    await connect_to_mongo()

    container = await build_container(settings, db_context.db)
    use_case = container.ingest_material
    user = await container.user_repo.get_by_email(args.email) if container.user_repo else None
    if not user:
        print(f"Conta não encontrada para o e-mail: {args.email}")
        await close_mongo_connection()
        sys.exit(2)

    print(f"🚀 Iniciando ingestão do PDF: {pdf_path} (Matéria: {subject}, conta: {args.email})...")
    inserted_count = await use_case.execute(
        pdf_path=pdf_path, subject=subject, title=title, source_name=os.path.basename(pdf_path),
        owner_id=user["id"],
    )
    print(f" Concluído! {inserted_count} chunks gravados no MongoDB.")

    await close_mongo_connection()

if __name__ == "__main__":
    asyncio.run(main())
