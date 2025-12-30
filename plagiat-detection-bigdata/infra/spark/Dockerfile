###############################################################################
#                    SPARK + S3 (MinIO Compatible) Image
#                    With AWS SDK and Hadoop-AWS JARs
###############################################################################

FROM apache/spark:3.5.0

USER root

# Versions des JARs (compatibilité critique !)
ENV HADOOP_AWS_VERSION=3.3.4
ENV AWS_SDK_VERSION=1.12.367

# Installer les dépendances Python nécessaires
RUN pip install --no-cache-dir numpy pandas pyarrow

# Téléchargement des JARs nécessaires pour S3/MinIO
RUN cd /opt/spark/jars && \
    curl -O https://repo1.maven.org/maven2/org/apache/hadoop/hadoop-aws/${HADOOP_AWS_VERSION}/hadoop-aws-${HADOOP_AWS_VERSION}.jar && \
    curl -O https://repo1.maven.org/maven2/com/amazonaws/aws-java-sdk-bundle/${AWS_SDK_VERSION}/aws-java-sdk-bundle-${AWS_SDK_VERSION}.jar && \
    chmod 644 *.jar

# Créer les répertoires de travail avec les bonnes permissions
RUN mkdir -p /opt/spark/work && \
    chmod -R 777 /opt/spark/work && \
    mkdir -p /opt/spark/logs && \
    chmod -R 777 /opt/spark/logs

# Configuration Spark par défaut pour S3
COPY spark-defaults.conf /opt/spark/conf/spark-defaults.conf

# L'utilisateur spark (UID 185) aura accès
USER 185
