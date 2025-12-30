#!/usr/bin/env python3
"""
=============================================================================
                    PLAGIARISM DETECTION - MAIN EXECUTION
                    Analyse de code depuis MinIO S3
=============================================================================
"""

import os
import sys
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, input_file_name, regexp_extract, lit
from pyspark.sql.types import StructType, StructField, StringType, IntegerType

# Import du moteur de détection
sys.path.insert(0, '/opt/spark/jobs')
from plagiarism_engine import PlagiarismDetector, CodePreprocessor, classify_plagiarism


def create_spark_session():
    """Crée une session Spark configurée pour MinIO."""
    return SparkSession.builder \
        .appName("Plagiarism-Detection-Engine") \
        .master("spark://spark-master:7077") \
        .config("spark.hadoop.fs.s3a.endpoint", "http://minio:9000") \
        .config("spark.hadoop.fs.s3a.access.key", "minioadmin") \
        .config("spark.hadoop.fs.s3a.secret.key", "minioadmin") \
        .config("spark.hadoop.fs.s3a.path.style.access", "true") \
        .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem") \
        .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false") \
        .config("spark.sql.adaptive.enabled", "true") \
        .getOrCreate()


def load_code_files_from_local(spark: SparkSession, path: str):
    """
    Charge les fichiers de code depuis le système de fichiers local.
    """
    import glob
    
    files_data = []
    file_id = 0
    
    for filepath in glob.glob(os.path.join(path, "*.py")):
        filename = os.path.basename(filepath)
        with open(filepath, 'r', encoding='utf-8') as f:
            code = f.read()
        files_data.append((file_id, filename, code))
        file_id += 1
    
    schema = StructType([
        StructField("id", IntegerType(), True),
        StructField("filename", StringType(), True),
        StructField("code", StringType(), True)
    ])
    
    return spark.createDataFrame(files_data, schema)


def load_code_files_from_s3(spark: SparkSession, bucket_path: str):
    """
    Charge les fichiers de code depuis MinIO S3.
    """
    # Lire les fichiers texte depuis S3
    df = spark.read.text(bucket_path)
    
    # Extraire le nom de fichier et regrouper le contenu
    df = df.withColumn(
        "filename",
        regexp_extract(input_file_name(), r"([^/]+)$", 1)
    )
    
    # Grouper par fichier et concaténer les lignes
    from pyspark.sql.functions import collect_list, concat_ws
    
    df = df.groupBy("filename").agg(
        concat_ws("\n", collect_list("value")).alias("code")
    )
    
    # Ajouter un ID
    from pyspark.sql.functions import monotonically_increasing_id
    df = df.withColumn("id", monotonically_increasing_id())
    
    return df.select("id", "filename", "code")


def upload_sample_files_to_s3(spark: SparkSession, local_path: str, bucket: str):
    """
    Upload les fichiers d'exemple vers MinIO.
    """
    print(f"📤 Upload des fichiers vers s3a://{bucket}/")
    
    df = load_code_files_from_local(spark, local_path)
    
    # Sauvegarder en format parquet sur S3
    df.write.mode("overwrite").parquet(f"s3a://{bucket}/code_files/")
    
    print(f"✅ {df.count()} fichiers uploadés")
    return df


def analyze_plagiarism(spark: SparkSession, df, threshold: float = 0.3):
    """
    Analyse les documents pour détecter le plagiat.
    """
    print("\n" + "=" * 60)
    print("🔍 ANALYSE DE PLAGIAT EN COURS...")
    print("=" * 60)
    
    print(f"\n📁 Documents à analyser: {df.count()}")
    df.select("id", "filename").show(truncate=False)
    
    # Initialiser le détecteur
    detector = PlagiarismDetector(
        spark,
        num_hash_tables=5,
        shingle_size=3,
        similarity_threshold=threshold
    )
    
    # Préparer les documents
    print("\n⚙️  Préprocessing des documents...")
    prepared_df = detector.prepare_documents(df)
    
    # Afficher un exemple de preprocessing
    print("\n📝 Exemple de preprocessing:")
    sample = prepared_df.select("filename", "tokens").first()
    print(f"   Fichier: {sample['filename']}")
    print(f"   Tokens (premiers 10): {sample['tokens'][:10]}...")
    
    # Entraîner le modèle
    print("\n🧠 Entraînement du modèle MinHash LSH...")
    detector.fit(prepared_df)
    
    # Trouver les paires similaires
    print("\n🔎 Recherche des paires similaires...")
    similar_pairs = detector.find_similar_pairs(prepared_df)
    
    return similar_pairs


def display_results(similar_pairs):
    """
    Affiche les résultats de manière formatée.
    """
    print("\n" + "=" * 60)
    print("📊 RÉSULTATS DE L'ANALYSE")
    print("=" * 60)
    
    if similar_pairs.count() == 0:
        print("\n✅ Aucun plagiat détecté au-dessus du seuil!")
        return
    
    print(f"\n⚠️  {similar_pairs.count()} paires suspectes détectées:\n")
    
    results = similar_pairs.collect()
    
    for row in results:
        similarity = row['similarity']
        level, description = classify_plagiarism(similarity)
        
        # Emoji selon le niveau
        emoji = {
            "CRITICAL": "🔴",
            "HIGH": "🟠",
            "MEDIUM": "🟡",
            "LOW": "🟢",
            "NONE": "⚪"
        }.get(level, "⚪")
        
        print(f"{emoji} [{level}] Similarité: {similarity:.1%}")
        print(f"   📄 {row['doc1_name']} ↔ {row['doc2_name']}")
        print(f"   💬 {description}")
        print()
    
    # Résumé statistique
    print("-" * 60)
    print("📈 RÉSUMÉ:")
    similar_pairs.describe("similarity").show()


def save_results_to_s3(spark: SparkSession, results, bucket: str = "results"):
    """
    Sauvegarde les résultats dans MinIO.
    """
    if results.count() > 0:
        output_path = f"s3a://{bucket}/plagiarism_report/"
        results.write.mode("overwrite").parquet(output_path)
        print(f"\n💾 Résultats sauvegardés: {output_path}")
        
        # Sauvegarder aussi en JSON pour lecture facile
        results.write.mode("overwrite").json(f"s3a://{bucket}/plagiarism_report_json/")


def main():
    """Point d'entrée principal."""
    print("=" * 60)
    print("🚀 PLAGIARISM DETECTION ENGINE")
    print("   Powered by Apache Spark + MinHash LSH")
    print("=" * 60)
    
    # Créer la session Spark
    spark = create_spark_session()
    print(f"\n✅ Spark Session créée: v{spark.version}")
    
    try:
        # Chemin local des fichiers d'exemple
        local_path = "/opt/spark/data/sample_code"
        
        # Vérifier si le dossier existe
        if os.path.exists(local_path):
            print(f"\n📂 Chargement depuis: {local_path}")
            df = load_code_files_from_local(spark, local_path)
        else:
            print(f"\n⚠️  Dossier {local_path} non trouvé")
            print("   Tentative de chargement depuis S3...")
            df = spark.read.parquet("s3a://raw-code/code_files/")
        
        if df.count() == 0:
            print("❌ Aucun fichier trouvé!")
            return 1
        
        # Upload vers S3 pour persistance
        print("\n📤 Sauvegarde des fichiers dans MinIO...")
        df.write.mode("overwrite").parquet("s3a://raw-code/code_files/")
        
        # Analyser le plagiat
        similar_pairs = analyze_plagiarism(spark, df, threshold=0.3)
        
        # Afficher les résultats
        display_results(similar_pairs)
        
        # Sauvegarder les résultats
        save_results_to_s3(spark, similar_pairs)
        
        print("\n" + "=" * 60)
        print("✅ ANALYSE TERMINÉE AVEC SUCCÈS!")
        print("=" * 60)
        
        return 0
        
    except Exception as e:
        print(f"\n❌ Erreur: {e}")
        import traceback
        traceback.print_exc()
        return 1
        
    finally:
        spark.stop()
        print("\n🛑 Session Spark fermée")


if __name__ == "__main__":
    sys.exit(main())
