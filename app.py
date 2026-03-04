import os
import json
import streamlit as st
import pandas as pd
from openai import OpenAI
from dotenv import load_dotenv

# Denne linje leder efter din .env fil og henter din API-nøgle
load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

if not OPENAI_API_KEY:
    st.warning("OPENAI_API_KEY mangler i din .env fil!")

client = OpenAI(api_key=OPENAI_API_KEY)

st.set_page_config(page_title="LogiCheck AI", layout="wide")

st.title("📦 LogiCheck AI – Fragt-detektiven")
st.write("Upload prisliste og faktura for at finde fejl.")

col1, col2 = st.columns(2)
with col1:
    price_file = st.file_uploader("Upload prisliste (CSV)", type=["csv"], key="price_list")
with col2:
    invoice_file = st.file_uploader("Upload faktura (CSV)", type=["csv"], key="invoice")

if "analysis_result" not in st.session_state:
    st.session_state.analysis_result = None

def call_openai_analysis(price_csv, invoice_csv):
    # Opdateret prompt for at gøre AI'en skarpere til komplekse industrifiler
    system_prompt = """
    Du er en nådesløs fragt-revisor. Din opgave er at finde overfaktureringer.
    
    Analyser data for:
    1. Zone-fejl: Er destinationen (f.eks. postnummer) faktureret til en dyrere zone-takst?
    2. Vægt-fejl: Er en lille forsendelse faktureret som en dyrere kategori (f.eks. palle)?
    3. Tillægs-fejl: Er Diesel eller Miljø-tillæg højere end aftalt?
    
    Du skal matche linjer baseret på logik (Vægt, Destination, Ydelse).
    
    SVAR KUN MED GYLDIG JSON:
    {"overfaktureringer": [{"Referencenummer": "...", "Overfakturering_DKK": 0, "reason": "forklaring på dansk"}]}
    """
    user_prompt = f"HER ER PRISLISTE:\n{price_csv}\n\nHER ER FAKTURA:\n{invoice_csv}"
    
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        response_format={ "type": "json_object" }
    )
    return json.loads(response.choices[0].message.content)

def smart_read_csv(file):
    """Læser CSV og gætter selv formatet (komma, semikolon osv.)"""
    try:
        # Læs de første par linjer for at gætte formatet
        df = pd.read_csv(file, sep=None, engine='python', encoding='utf-8')
        return df
    except Exception:
        # Fallback hvis encoding driller
        file.seek(0)
        return pd.read_csv(file, sep=None, engine='python', encoding='latin-1')

if st.button("Analyser nu", type="primary"):
    if price_file and invoice_file:
        with st.spinner("Analyserer komplekse fragtdata..."):
            try:
                price_df = smart_read_csv(price_file)
                invoice_df = smart_read_csv(invoice_file)
                
                # Vis preview af data så brugeren ved det er læst korrekt
                with st.expander("Se indlæst data"):
                    st.write("Prisliste:", price_df.head())
                    st.write("Faktura:", invoice_df.head())
                
                result = call_openai_analysis(price_df.to_csv(index=False), invoice_df.to_csv(index=False))
                st.session_state.analysis_result = result
            except Exception as e:
                st.error(f"Fejl ved læsning af filer: {e}")
    else:
        st.error("Upload venligst begge filer.")

# --- OPSUMMERING ---
if st.session_state.analysis_result:
    res = st.session_state.analysis_result
    st.markdown("---")
    
    key = "overfaktureringer" if "overfaktureringer" in res else "discrepancies"
    
    if key in res and len(res[key]) > 0:
        st.header("📊 Revisionsrapport")
        df_final = pd.DataFrame(res[key])
        
        # Find kolonne med beløb
        diff_cols = [c for c in df_final.columns if 'overfakturering' in c.lower() or 'diff' in c.lower()]
        total_tab = df_final[diff_cols[0]].sum() if diff_cols else 0
        
        col_m1, col_m2, col_m3 = st.columns(3)
        col_m1.metric("Fundne fejl", len(df_final))
        col_m2.metric("Samlet tab fundet", f"{total_tab:,.2f} DKK")
        col_m3.metric("Status", "Krav klar")

        st.subheader("Detaljeret oversigt over fejl")
        st.dataframe(df_final, use_container_width=True)
        
        mail_tekst = f"Vedr. fejl på faktura. Vi har fundet {total_tab:,.2f} DKK i overfakturering..."
        st.text_area("Klage-tekst:", value=mail_tekst, height=150)
    else:
        st.success("🎉 Ingen overfaktureringer fundet! Din fragtfaktura stemmer overens med prislisten.")