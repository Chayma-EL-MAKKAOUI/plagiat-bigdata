"""
🔍 PLAGIARISM DETECTION - Interface Simple et Moderne
"""

import streamlit as st
import pandas as pd
import json
import os
import boto3
from botocore.client import Config
from datetime import datetime
import plotly.express as px

# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION PAGE
# ═══════════════════════════════════════════════════════════════════════════════

st.set_page_config(
    page_title="Détection de Plagiat",
    page_icon="🔍",
    layout="wide"
)

# CSS MODERNE ET ÉPURÉ
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }
    
    #MainMenu, header, footer {visibility: hidden;}
    
    .main .block-container {
        padding: 2rem 3rem;
        max-width: 1400px;
    }
    
    /* Hero Title */
    .hero {
        text-align: center;
        padding: 2rem 0 3rem;
    }
    
    .hero h1 {
        font-size: 3rem;
        font-weight: 800;
        background: linear-gradient(135deg, #6366f1, #8b5cf6, #d946ef);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.5rem;
    }
    
    .hero p {
        color: #64748b;
        font-size: 1.1rem;
    }
    
    /* Stat Cards */
    .stats-grid {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 1rem;
        margin: 2rem 0;
    }
    
    .stat-card {
        background: white;
        border-radius: 16px;
        padding: 1.5rem;
        text-align: center;
        box-shadow: 0 4px 20px rgba(0,0,0,0.05);
        border: 1px solid #e2e8f0;
    }
    
    .stat-number {
        font-size: 2.5rem;
        font-weight: 700;
        background: linear-gradient(135deg, #6366f1, #8b5cf6);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    
    .stat-label {
        color: #64748b;
        font-size: 0.9rem;
        margin-top: 0.25rem;
    }
    
    /* Result Cards */
    .result-item {
        background: white;
        border-radius: 12px;
        padding: 1.25rem 1.5rem;
        margin: 0.75rem 0;
        display: flex;
        justify-content: space-between;
        align-items: center;
        box-shadow: 0 2px 10px rgba(0,0,0,0.04);
        border: 1px solid #e2e8f0;
        transition: transform 0.2s, box-shadow 0.2s;
    }
    
    .result-item:hover {
        transform: translateY(-2px);
        box-shadow: 0 8px 25px rgba(0,0,0,0.08);
    }
    
    .result-high { border-left: 4px solid #ef4444; }
    .result-medium { border-left: 4px solid #f59e0b; }
    .result-low { border-left: 4px solid #22c55e; }
    
    .files-pair {
        display: flex;
        align-items: center;
        gap: 0.75rem;
    }
    
    .file-name {
        background: #f1f5f9;
        padding: 0.4rem 0.8rem;
        border-radius: 6px;
        font-family: 'Monaco', monospace;
        font-size: 0.85rem;
        color: #334155;
    }
    
    .arrow {
        color: #94a3b8;
        font-size: 1.2rem;
    }
    
    .similarity-badge {
        font-size: 1.25rem;
        font-weight: 700;
        padding: 0.5rem 1rem;
        border-radius: 8px;
    }
    
    .badge-high { background: #fef2f2; color: #ef4444; }
    .badge-medium { background: #fffbeb; color: #f59e0b; }
    .badge-low { background: #f0fdf4; color: #22c55e; }
    
    /* Upload Zone */
    .upload-zone {
        border: 2px dashed #cbd5e1;
        border-radius: 16px;
        padding: 3rem 2rem;
        text-align: center;
        background: #f8fafc;
        transition: all 0.3s;
    }
    
    .upload-zone:hover {
        border-color: #6366f1;
        background: #f5f3ff;
    }
    
    /* Buttons */
    .stButton > button {
        background: linear-gradient(135deg, #6366f1, #8b5cf6);
        color: white;
        border: none;
        border-radius: 10px;
        padding: 0.75rem 2rem;
        font-weight: 600;
        font-size: 1rem;
        transition: all 0.3s;
    }
    
    .stButton > button:hover {
        transform: translateY(-2px);
        box-shadow: 0 8px 20px rgba(99, 102, 241, 0.4);
    }
    
    /* Empty State */
    .empty-state {
        text-align: center;
        padding: 4rem 2rem;
    }
    
    .empty-icon {
        font-size: 4rem;
        margin-bottom: 1rem;
    }
    
    .empty-title {
        color: #334155;
        font-size: 1.5rem;
        font-weight: 600;
        margin-bottom: 0.5rem;
    }
    
    .empty-text {
        color: #64748b;
    }
    
    /* Section headers */
    .section-title {
        font-size: 1.25rem;
        font-weight: 600;
        color: #1e293b;
        margin: 2rem 0 1rem;
        padding-bottom: 0.5rem;
        border-bottom: 2px solid #e2e8f0;
    }
    
    /* File list */
    .file-item {
        display: flex;
        align-items: center;
        gap: 1rem;
        padding: 0.75rem 1rem;
        background: white;
        border-radius: 8px;
        margin: 0.5rem 0;
        border: 1px solid #e2e8f0;
    }
    
    .file-icon {
        font-size: 1.5rem;
    }
    
    .file-info {
        flex: 1;
    }
    
    .file-size {
        color: #94a3b8;
        font-size: 0.8rem;
    }
</style>
""", unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════════════════════════
# CLIENT MINIO
# ═══════════════════════════════════════════════════════════════════════════════

class MinIOClient:
    def __init__(self):
        self.endpoint = os.getenv("MINIO_ENDPOINT", "minio:9000")
        self.client = boto3.client(
            's3',
            endpoint_url=f"http://{self.endpoint}",
            aws_access_key_id=os.getenv("MINIO_ACCESS_KEY", "minioadmin"),
            aws_secret_access_key=os.getenv("MINIO_SECRET_KEY", "minioadmin"),
            config=Config(signature_version='s3v4'),
            region_name='us-east-1'
        )
    
    def upload_file(self, bucket, key, content):
        try:
            self.client.put_object(Bucket=bucket, Key=key, Body=content)
            return True
        except Exception as e:
            st.error(f"Erreur: {e}")
            return False
    
    def get_results(self):
        try:
            response = self.client.list_objects_v2(
                Bucket='results', 
                Prefix='plagiarism_report_json/'
            )
            results = []
            if 'Contents' in response:
                for obj in response['Contents']:
                    if obj['Key'].endswith('.json'):
                        data = self.client.get_object(Bucket='results', Key=obj['Key'])
                        content = data['Body'].read().decode('utf-8')
                        for line in content.strip().split('\n'):
                            if line:
                                results.append(json.loads(line))
            return results
        except:
            return []
    
    def list_files(self, bucket='raw-code'):
        try:
            response = self.client.list_objects_v2(Bucket=bucket)
            files = []
            if 'Contents' in response:
                for obj in response['Contents']:
                    files.append({
                        'name': obj['Key'].split('/')[-1],
                        'path': obj['Key'],
                        'size': obj['Size'],
                        'date': obj['LastModified']
                    })
            return files
        except:
            return []


# ═══════════════════════════════════════════════════════════════════════════════
# HELPER FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════════

def get_similarity_class(sim):
    if sim >= 0.7:
        return "high", "#ef4444"
    elif sim >= 0.5:
        return "medium", "#f59e0b"
    return "low", "#22c55e"


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN APP
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    # Hero
    st.markdown("""
    <div class="hero">
        <h1>🔍 Détection de Plagiat</h1>
        <p>Analysez et comparez vos fichiers de code avec MinHash + LSH</p>
    </div>
    """, unsafe_allow_html=True)
    
    client = MinIOClient()
    
    # Navigation simple avec tabs
    tab1, tab2, tab3 = st.tabs(["📤 Upload", "📊 Résultats", "📁 Fichiers"])
    
    # ═══════════════════════════════════════════════════════════════════════════
    # TAB 1: UPLOAD
    # ═══════════════════════════════════════════════════════════════════════════
    with tab1:
        col1, col2 = st.columns([1, 1], gap="large")
        
        with col1:
            st.markdown('<div class="section-title">📁 Uploader des fichiers</div>', unsafe_allow_html=True)
            
            uploaded = st.file_uploader(
                "Glissez vos fichiers ici",
                type=['py', 'java', 'cpp', 'c', 'js', 'ts', 'go', 'txt', 'cs'],
                accept_multiple_files=True,
                label_visibility="collapsed"
            )
            
            if uploaded:
                st.write(f"**{len(uploaded)} fichier(s) sélectionné(s)**")
                for f in uploaded:
                    st.markdown(f"- `{f.name}` ({f.size/1024:.1f} KB)")
                
                if st.button(f"⬆️ Envoyer les fichiers", use_container_width=True):
                    progress = st.progress(0)
                    success = 0
                    for i, f in enumerate(uploaded):
                        content = f.read()
                        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
                        key = f"uploads/{ts}/{f.name}"
                        if client.upload_file('raw-code', key, content):
                            success += 1
                        progress.progress((i + 1) / len(uploaded))
                    st.success(f"✓ {success} fichier(s) uploadé(s)!")
                    st.balloons()
        
        with col2:
            st.markdown('<div class="section-title">✏️ Coller du code</div>', unsafe_allow_html=True)
            
            filename = st.text_input("Nom du fichier", value="code.py")
            code = st.text_area("Code source", height=200, placeholder="Collez votre code ici...")
            
            if st.button("💾 Sauvegarder", use_container_width=True):
                if code.strip():
                    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
                    key = f"uploads/{ts}/{filename}"
                    if client.upload_file('raw-code', key, code.encode()):
                        st.success(f"✓ {filename} sauvegardé!")
                else:
                    st.warning("Veuillez entrer du code")
        
        st.markdown("---")
        
        st.markdown('<div class="section-title">🚀 Lancer l\'analyse</div>', unsafe_allow_html=True)
        
        st.info("""
        **Commande à exécuter dans le terminal :**
        ```bash
        docker exec spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 --py-files /opt/spark/jobs/plagiarism_engine.py /opt/spark/jobs/run_detection.py
        ```
        Actualisez ensuite l'onglet **Résultats**.
        """)
    
    # ═══════════════════════════════════════════════════════════════════════════
    # TAB 2: RÉSULTATS
    # ═══════════════════════════════════════════════════════════════════════════
    with tab2:
        if st.button("🔄 Actualiser", key="refresh"):
            st.rerun()
        
        results = client.get_results()
        
        if results:
            df = pd.DataFrame(results)
            
            # Normaliser les colonnes
            if 'doc1_name' in df.columns:
                df = df.rename(columns={'doc1_name': 'file1', 'doc2_name': 'file2'})
            
            # Stats
            total = len(df)
            high = len(df[df['similarity'] >= 0.7]) if 'similarity' in df.columns else 0
            avg = df['similarity'].mean() if 'similarity' in df.columns else 0
            max_sim = df['similarity'].max() if 'similarity' in df.columns else 0
            
            st.markdown(f"""
            <div class="stats-grid">
                <div class="stat-card">
                    <div class="stat-number">{total}</div>
                    <div class="stat-label">Paires analysées</div>
                </div>
                <div class="stat-card">
                    <div class="stat-number" style="-webkit-text-fill-color: #ef4444;">{high}</div>
                    <div class="stat-label">Plagiats probables</div>
                </div>
                <div class="stat-card">
                    <div class="stat-number">{avg*100:.0f}%</div>
                    <div class="stat-label">Similarité moyenne</div>
                </div>
                <div class="stat-card">
                    <div class="stat-number">{max_sim*100:.0f}%</div>
                    <div class="stat-label">Similarité max</div>
                </div>
            </div>
            """, unsafe_allow_html=True)
            
            # Graphique
            if 'similarity' in df.columns and len(df) > 0:
                df['pair'] = df['file1'].str.split('/').str[-1] + ' ↔ ' + df['file2'].str.split('/').str[-1]
                df['pct'] = df['similarity'] * 100
                
                fig = px.bar(
                    df.sort_values('similarity'),
                    x='pct',
                    y='pair',
                    orientation='h',
                    color='pct',
                    color_continuous_scale=['#22c55e', '#f59e0b', '#ef4444'],
                    range_color=[0, 100]
                )
                
                fig.update_layout(
                    height=max(350, len(df) * 45),
                    margin=dict(l=10, r=10, t=20, b=10),
                    xaxis_title="Similarité (%)",
                    yaxis_title="",
                    showlegend=False,
                    coloraxis_showscale=False,
                    plot_bgcolor='rgba(0,0,0,0)',
                    paper_bgcolor='rgba(0,0,0,0)'
                )
                
                fig.add_vline(x=70, line_dash="dash", line_color="#ef4444")
                fig.add_annotation(x=72, y=len(df)-1, text="Seuil plagiat", showarrow=False, 
                                   font=dict(color="#ef4444", size=10))
                
                st.plotly_chart(fig, use_container_width=True)
            
            # Liste des résultats
            st.markdown('<div class="section-title">📋 Détails des comparaisons</div>', unsafe_allow_html=True)
            
            for _, row in df.sort_values('similarity', ascending=False).iterrows():
                sim = row.get('similarity', 0)
                level, color = get_similarity_class(sim)
                f1 = row.get('file1', 'N/A').split('/')[-1]
                f2 = row.get('file2', 'N/A').split('/')[-1]
                
                st.markdown(f"""
                <div class="result-item result-{level}">
                    <div class="files-pair">
                        <span class="file-name">{f1}</span>
                        <span class="arrow">↔</span>
                        <span class="file-name">{f2}</span>
                    </div>
                    <div class="similarity-badge badge-{level}">{sim*100:.1f}%</div>
                </div>
                """, unsafe_allow_html=True)
        
        else:
            st.markdown("""
            <div class="empty-state">
                <div class="empty-icon">📭</div>
                <div class="empty-title">Aucun résultat</div>
                <div class="empty-text">Uploadez des fichiers et lancez une analyse Spark pour voir les résultats.</div>
            </div>
            """, unsafe_allow_html=True)
    
    # ═══════════════════════════════════════════════════════════════════════════
    # TAB 3: FICHIERS
    # ═══════════════════════════════════════════════════════════════════════════
    with tab3:
        st.markdown('<div class="section-title">📁 Fichiers dans MinIO</div>', unsafe_allow_html=True)
        
        files = client.list_files('raw-code')
        
        if files:
            for f in files:
                name = f['name'] or f['path']
                size = f['size'] / 1024
                date = f['date'].strftime('%d/%m/%Y %H:%M') if hasattr(f['date'], 'strftime') else str(f['date'])
                
                st.markdown(f"""
                <div class="file-item">
                    <span class="file-icon">📄</span>
                    <div class="file-info">
                        <strong>{name}</strong>
                        <div class="file-size">{size:.1f} KB • {date}</div>
                    </div>
                </div>
                """, unsafe_allow_html=True)
        else:
            st.info("Aucun fichier uploadé.")


if __name__ == "__main__":
    main()
