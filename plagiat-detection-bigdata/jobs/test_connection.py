#!/usr/bin/env python3
"""
Test de connexion Spark ↔ MinIO (S3)
Script autonome pour valider l'infrastructure
"""

from pyspark.sql import SparkSession
from pyspark.sql.types import StructType, StructField, StringType, IntegerType
import sys

def main():
    print("=" * 60)
    print("🚀 TEST CONNEXION SPARK ↔ MinIO")
    print("=" * 60)
    
    # Création de la SparkSession
    spark = SparkSession.builder \
        .appName("Test-Spark-MinIO") \
        .master("spark://spark-master:7077") \
        .config("spark.hadoop.fs.s3a.endpoint", "http://minio:9000") \
        .config("spark.hadoop.fs.s3a.access.key", "minioadmin") \
        .config("spark.hadoop.fs.s3a.secret.key", "minioadmin") \
        .config("spark.hadoop.fs.s3a.path.style.access", "true") \
        .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem") \
        .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false") \
        .getOrCreate()
    
    print(f"✅ SparkSession créée : v{spark.version}")
    print(f"📍 Master : {spark.sparkContext.master}")
    
    # Données de test
    schema = StructType([
        StructField("id", IntegerType(), True),
        StructField("message", StringType(), True)
    ])
    
    test_data = [
        (1, "Hello from Spark!"),
        (2, "Connexion MinIO OK"),
        (3, "Infrastructure validée")
    ]
    
    df = spark.createDataFrame(test_data, schema)
    
    # Écriture sur MinIO
    output_path = "s3a://raw-code/connection-test/"
    print(f"\n📤 Écriture sur {output_path}...")
    
    try:
        df.write.mode("overwrite").parquet(output_path)
        print("✅ Écriture réussie!")
    except Exception as e:
        print(f"❌ Erreur d'écriture: {e}")
        spark.stop()
        sys.exit(1)
    
    # Lecture depuis MinIO
    print(f"\n📥 Lecture depuis {output_path}...")
    try:
        df_read = spark.read.parquet(output_path)
        count = df_read.count()
        print(f"✅ Lecture réussie! {count} enregistrements")
        df_read.show()
    except Exception as e:
        print(f"❌ Erreur de lecture: {e}")
        spark.stop()
        sys.exit(1)
    
    # Résultat final
    print("\n" + "=" * 60)
    print("🎉 TOUS LES TESTS SONT PASSÉS!")
    print("=" * 60)
    print("✅ Spark Master : connecté")
    print("✅ MinIO S3 : accessible")
    print("✅ Écriture Parquet : OK")
    print("✅ Lecture Parquet : OK")
    print("=" * 60)
    
    spark.stop()
    return 0

if __name__ == "__main__":
    sys.exit(main())
