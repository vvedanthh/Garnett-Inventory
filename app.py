import streamlit as st
import psycopg2
import pandas as pd
from sqlalchemy import create_engine
from datetime import date, timedelta
# --- 🔒 SECURITY LOGIN SCREEN ---
if "logged_in" not in st.session_state:
    st.session_state["logged_in"] = False

if not st.session_state["logged_in"]:
    st.set_page_config(page_title="Garnett Login", layout="centered")
    st.title("🔒 Garnett Paper - Secure Access")
    pwd = st.text_input("Enter Factory Password:", type="password")
    
    if st.button("Unlock System"):
        # You can change "Factory2026" to whatever password you want your team to use
        if pwd == "Garnett@2026": 
            st.session_state["logged_in"] = True
            st.rerun()
        else:
            st.error("Incorrect password. Access denied.")
    
    # This command stops the rest of the app from running until they log in
    st.stop() 

# --- CLOUD DATABASE SETUP ---
# (The rest of your existing code stays exactly the same from here down!)
DB_URL = "postgresql://postgres.vuereioksqxqijvpwrqv:GarnettPaper%40000@aws-1-ap-south-1.pooler.supabase.com:6543/postgres?sslmode=require"

# --- CLOUD DATABASE SETUP ---
DB_URL = "postgresql://postgres.vuereioksqxqijvpwrqv:GarnettPaper%40000@aws-1-ap-south-1.pooler.supabase.com:6543/postgres?sslmode=require"
# Create engines for Pandas and Direct Execution
engine = create_engine(DB_URL)
conn = psycopg2.connect(DB_URL)
c = conn.cursor()

# Create Tables in the Cloud
c.execute('''
    CREATE TABLE IF NOT EXISTS reels (
        reel_no TEXT PRIMARY KEY,
        production_date TEXT,
        quality TEXT,
        bf REAL,
        gsm REAL,
        size REAL,
        weight REAL,
        status TEXT,
        consignee TEXT,
        dispatch_date TEXT,
        dispatch_type TEXT,
        packing_list_id TEXT,
        fiscal_year TEXT
    )
''')
c.execute("CREATE TABLE IF NOT EXISTS qualities (name TEXT PRIMARY KEY)")
conn.commit()

# --- AUTOMATIC DEAD STOCK ASSIGNMENT ---
fifteen_days_ago = (date.today() - timedelta(days=15)).strftime("%Y-%m-%d")
c.execute("UPDATE reels SET status = 'DEAD_STOCK' WHERE status = 'AVAILABLE' AND production_date < %s", (fifteen_days_ago,))
conn.commit()

# --- APP CONFIGURATION ---
st.set_page_config(page_title="Garnett Paper Inventory", layout="wide")
st.title("🏭 Garnett Paper Inventory Management")

# --- GLOBAL FISCAL YEAR SELECTOR ---
st.sidebar.markdown("### 📅 Set Operating Year")
active_fy = st.sidebar.selectbox(
    "Active Fiscal Year", 
    ["2025-2026", "2026-2027", "2027-2028", "2028-2029"], 
    index=1 
)
fy_code = active_fy.replace("20", "").replace("-", "") 
st.sidebar.markdown("---")

menu = st.sidebar.radio("Navigation", [
    "📊 Live Inventory & Dead Stock", 
    "➕ Add Production (IN)", 
    "🚚 Build Packing List (OUT)", 
    "📦 Dispatch History & Returns",
    "📜 Super Master Log",
    "⚙️ Settings"
])
st.sidebar.markdown("---")

def get_qualities():
    return pd.read_sql_query("SELECT name FROM qualities", engine)['name'].tolist()

def clean_display(df):
    if not df.empty:
        if 'reel_no' in df.columns:
            df['reel_no'] = df['reel_no'].apply(lambda x: str(x).split(' (')[0])
        if 'bf' in df.columns: df['bf'] = df['bf'].astype(int)
        if 'gsm' in df.columns: df['gsm'] = df['gsm'].astype(int)
        if 'weight' in df.columns: df['weight'] = df['weight'].astype(int)
        if 'size' in df.columns: df['size'] = df['size'].astype(float).apply(lambda x: int(x) if x.is_integer() else x)
    return df

# --- 1. LIVE INVENTORY & DEAD STOCK ---
if menu == "📊 Live Inventory & Dead Stock":
    tab1, tab2 = st.tabs(["🟢 Live Available Stock", "🧟 Dead Stock Management"])
    
    with tab1:
        st.header(f"Live Stock ({active_fy})")
        df = pd.read_sql_query("SELECT reel_no, production_date, quality, bf, gsm, size, weight FROM reels WHERE status = 'AVAILABLE' AND fiscal_year = %s", engine, params=(active_fy,))
        df = clean_display(df)
        
        if not df.empty:
            df['production_date'] = pd.to_datetime(df['production_date']).dt.date
            st.sidebar.header("Filter Live Stock")
            
            min_date, max_date = df['production_date'].min(), df['production_date'].max()
            date_range = st.sidebar.date_input("Production Date Range", value=(min_date, max_date), min_value=min_date, max_value=max_date)
            
            bf_options = ["All"] + sorted(df['bf'].unique().tolist())
            gsm_options = ["All"] + sorted(df['gsm'].unique().tolist())
            size_options = ["All"] + sorted(df['size'].unique().tolist())
            
            selected_bf = st.sidebar.selectbox("BF", bf_options)
            selected_gsm = st.sidebar.selectbox("GSM", gsm_options)
            selected_size = st.sidebar.selectbox("Size", size_options)
            
            filtered_df = df.copy()
            if len(date_range) == 2:
                filtered_df = filtered_df[(filtered_df['production_date'] >= date_range[0]) & (filtered_df['production_date'] <= date_range[1])]
            if selected_bf != "All": filtered_df = filtered_df[filtered_df['bf'] == selected_bf]
            if selected_gsm != "All": filtered_df = filtered_df[filtered_df['gsm'] == selected_gsm]
            if selected_size != "All": filtered_df = filtered_df[filtered_df['size'] == selected_size]
            
            col1, col2 = st.columns(2)
            col1.metric("Live Reels", len(filtered_df))
            col2.metric("Total Live Weight (Kgs)", int(filtered_df['weight'].sum()))
            
            st.markdown("### Select Reels to manually move to Dead Stock")
            filtered_df.insert(0, "Select", False)
            edited_df = st.data_editor(filtered_df, hide_index=True, disabled=df.columns, use_container_width=True)
            
            selected_for_dead = edited_df[edited_df["Select"] == True]["reel_no"].tolist()
            if len(selected_for_dead) > 0:
                if st.button(f"Move {len(selected_for_dead)} selected reels to Dead Stock"):
                    for r in selected_for_dead:
                        db_r = f"{r} ({fy_code})" 
                        c.execute("UPDATE reels SET status = 'DEAD_STOCK' WHERE reel_no = %s", (db_r,))
                    conn.commit()
                    st.success("Moved successfully!")
                    st.rerun()
        else:
            st.info(f"No live stock available for {active_fy}.")

    with tab2:
        st.header(f"Dead Stock Inventory ({active_fy})")
        df_dead = pd.read_sql_query("SELECT reel_no, production_date, quality, bf, gsm, size, weight FROM reels WHERE status = 'DEAD_STOCK' AND fiscal_year = %s", engine, params=(active_fy,))
        df_dead = clean_display(df_dead)
        if not df_dead.empty:
            st.dataframe(df_dead, hide_index=True, use_container_width=True)
        else:
            st.success("No dead stock right now.")

# --- 2. ADD PRODUCTION ---
elif menu == "➕ Add Production (IN)":
    st.header(f"Log New Production for {active_fy}")
    with st.form("add_reel_form"):
        col1, col2, col3 = st.columns(3)
        raw_reel_no = col1.text_input("Clean Reel Number")
        prod_date = col2.date_input("Production Date", value=date.today())
        quality = col3.selectbox("Quality", get_qualities())
        
        bf = col1.number_input("BF", min_value=0, step=1, value=16)
        gsm = col2.number_input("GSM", min_value=0, step=1, value=120)
        size = col3.number_input("Size", min_value=0.0, step=0.5, value=36.0)
        weight = st.number_input("Weight (Kgs)", min_value=0, step=1)
        
        submit = st.form_submit_button("➕ Add to Live Inventory")
        if submit and raw_reel_no:
            unique_reel_no = f"{raw_reel_no} ({fy_code})" 
            try:
                c.execute("INSERT INTO reels (reel_no, production_date, quality, bf, gsm, size, weight, status, fiscal_year) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                          (unique_reel_no, prod_date.strftime("%Y-%m-%d"), quality, bf, gsm, size, weight, "AVAILABLE", active_fy))
                conn.commit()
                st.success(f"Added Reel #{raw_reel_no} successfully!")
            except psycopg2.IntegrityError:
                conn.rollback()
                st.error(f"Reel #{raw_reel_no} already exists in {active_fy}!")

# --- 3. PACKING LIST & DISPATCH ---
elif menu == "🚚 Build Packing List (OUT)":
    st.header(f"Create Packing List ({active_fy})")
    df = pd.read_sql_query("SELECT reel_no, status, production_date, bf, gsm, size, weight FROM reels WHERE status IN ('AVAILABLE', 'DEAD_STOCK') AND fiscal_year = %s", engine, params=(active_fy,))
    df = clean_display(df)
    
    if not df.empty:
        df['production_date'] = pd.to_datetime(df['production_date']).dt.date
        col1, col2, col3, col4 = st.columns(4)
        
        search_date = col1.date_input("Filter by Prod. Date", value=None)
        search_bf = col2.text_input("Filter by BF")
        search_gsm = col3.text_input("Filter by GSM")
        search_size = col4.text_input("Filter by Size")
        
        filtered_df = df.copy()
        if search_date: filtered_df = filtered_df[filtered_df['production_date'] == search_date]
        if search_bf: filtered_df = filtered_df[filtered_df['bf'].astype(str) == search_bf]
        if search_gsm: filtered_df = filtered_df[filtered_df['gsm'].astype(str) == search_gsm]
        if search_size: filtered_df = filtered_df[filtered_df['size'].astype(str) == search_size]
        
        filtered_df.insert(0, "Load to Truck", False)
        edited_df = st.data_editor(filtered_df, hide_index=True, disabled=df.columns, height=300, use_container_width=True)
        
        selected_reels = edited_df[edited_df["Load to Truck"] == True]["reel_no"].tolist()
        
        if len(selected_reels) > 0:
            st.write(f"**Reels Selected:** {len(selected_reels)}")
            with st.form("dispatch_form"):
                col_a, col_b, col_c = st.columns(3)
                packing_list_id = col_a.text_input("Packing List / Challan No.")
                consignee = col_b.text_input("Consignee Name")
                dispatch_date = col_c.date_input("Date of Dispatch", value=date.today())
                dispatch_type = st.selectbox("Action Type", ["DISPATCH", "CORRECTION"])
                
                if st.form_submit_button("📤 Dispatch Selected Reels"):
                    if not packing_list_id:
                        st.error("Please enter a Packing List or Challan Number.")
                    else:
                        for r in selected_reels:
                            db_r = f"{r} ({fy_code})" 
                            c.execute("UPDATE reels SET status='DISPATCHED', consignee=%s, dispatch_date=%s, dispatch_type=%s, packing_list_id=%s WHERE reel_no=%s",
                                      (consignee, dispatch_date.strftime("%Y-%m-%d"), dispatch_type, packing_list_id, db_r))
                        conn.commit()
                        st.success(f"Successfully dispatched {len(selected_reels)} reels!")
                        st.rerun()
    else:
        st.info(f"No reels available for dispatch in {active_fy}.")

# --- 4. DISPATCH HISTORY & RETURNS ---
elif menu == "📦 Dispatch History & Returns":
    st.header(f"Dispatched Records ({active_fy})")
    lists_df = pd.read_sql_query("SELECT DISTINCT packing_list_id, consignee, dispatch_date FROM reels WHERE status = 'DISPATCHED' AND fiscal_year = %s ORDER BY dispatch_date DESC", engine, params=(active_fy,))
    
    if not lists_df.empty:
        for index, row in lists_df.iterrows():
            pl_id = row['packing_list_id']
            with st.expander(f"📦 Packing List: {pl_id} | Consignee: {row['consignee']} | Date: {row['dispatch_date']}"):
                reels_in_list = pd.read_sql_query("SELECT reel_no, quality, bf, gsm, size, weight FROM reels WHERE packing_list_id = %s", engine, params=(pl_id,))
                reels_in_list = clean_display(reels_in_list)
                
                reels_in_list.insert(0, "Return", False)
                edited_returns = st.data_editor(reels_in_list, hide_index=True, disabled=reels_in_list.columns.drop("Return"), key=f"edit_{pl_id}", use_container_width=True)
                
                reels_to_return = edited_returns[edited_returns["Return"] == True]["reel_no"].tolist()
                
                if len(reels_to_return) > 0:
                    if st.button(f"↩️ Return {len(reels_to_return)} Selected Reels to Stock", key=f"btn_{pl_id}"):
                        for r in reels_to_return:
                            db_r = f"{r} ({fy_code})" 
                            c.execute("UPDATE reels SET status='AVAILABLE', consignee=NULL, dispatch_date=NULL, dispatch_type=NULL, packing_list_id=NULL WHERE reel_no=%s", (db_r,))
                        conn.commit()
                        st.success(f"Successfully returned {len(reels_to_return)} reels.")
                        st.rerun()
    else:
        st.info("No dispatches recorded yet for this year.")

# --- 5. SUPER MASTER LOG ---
elif menu == "📜 Super Master Log":
    st.header(f"Control Center & Full Ledger ({active_fy})")
    
    df = pd.read_sql_query("SELECT reel_no, production_date, quality, bf, gsm, size, weight, status, dispatch_date, consignee, packing_list_id FROM reels WHERE fiscal_year = %s ORDER BY production_date DESC", engine, params=(active_fy,))
    df = clean_display(df)
    
    if not df.empty:
        df['production_date'] = pd.to_datetime(df['production_date']).dt.date
        col1, col2 = st.columns(2)
        min_date, max_date = df['production_date'].min(), df['production_date'].max()
        date_range = col1.date_input("Filter by Production Date Range", value=(min_date, max_date), min_value=min_date, max_value=max_date)
        status_filter = col2.selectbox("Filter by Status", ["All", "AVAILABLE", "DISPATCHED", "DEAD_STOCK"])
        
        filtered_df = df.copy()
        if len(date_range) == 2:
            filtered_df = filtered_df[(filtered_df['production_date'] >= date_range[0]) & (filtered_df['production_date'] <= date_range[1])]
        if status_filter != "All":
            filtered_df = filtered_df[filtered_df['status'] == status_filter]
            
        st.dataframe(filtered_df, hide_index=True, use_container_width=True, height=300)
        
        csv = filtered_df.to_csv(index=False).encode('utf-8')
        st.download_button("💾 Download Full Log", data=csv, file_name=f'production_log_{active_fy}.csv', mime='text/csv')

    st.markdown("---")
    
    st.header("⚡ Power Actions (Edit/Delete Any Reel)")
    search_reel = st.text_input("🔍 Search Clean Reel Number from the table above (e.g., 1010001):")
    
    if search_reel:
        db_search = f"{search_reel} ({fy_code})" 
        df_search = pd.read_sql_query("SELECT * FROM reels WHERE reel_no = %s", engine, params=(db_search,))
        
        if not df_search.empty:
            reel_data = df_search.iloc[0]
            
            with st.form("edit_form"):
                st.subheader(f"Modifying Reel: {search_reel}")
                st.markdown("**Core Specifications:**")
                col1, col2, col3 = st.columns(3)
                new_bf = col1.number_input("BF", value=int(reel_data['bf']))
                new_gsm = col2.number_input("GSM", value=int(reel_data['gsm']))
                new_size = col3.number_input("Size", value=float(reel_data['size']))
                new_weight = col1.number_input("Weight", value=int(reel_data['weight']))
                new_status = col2.selectbox("Status", ["AVAILABLE", "DISPATCHED", "DEAD_STOCK"], index=["AVAILABLE", "DISPATCHED", "DEAD_STOCK"].index(reel_data['status']))
                
                st.markdown("**Dispatch Details (Applies only if Status is DISPATCHED):**")
                col_a, col_b, col_c = st.columns(3)
                
                cur_pl = str(reel_data['packing_list_id']) if pd.notna(reel_data['packing_list_id']) else ""
                cur_cons = str(reel_data['consignee']) if pd.notna(reel_data['consignee']) else ""
                
                try:
                    cur_date = pd.to_datetime(reel_data['dispatch_date']).date() if pd.notna(reel_data['dispatch_date']) else date.today()
                except:
                    cur_date = date.today()
                    
                cur_type = str(reel_data['dispatch_type']) if pd.notna(reel_data['dispatch_type']) else "DISPATCH"
                type_index = 0 if cur_type == "DISPATCH" else 1

                new_pl = col_a.text_input("Packing List", value=cur_pl)
                new_consignee = col_b.text_input("Consignee", value=cur_cons)
                new_d_date = col_c.date_input("Dispatch Date", value=cur_date)
                new_d_type = col_a.selectbox("Action Type", ["DISPATCH", "CORRECTION"], index=type_index)
                
                confirm_edit = st.checkbox("I confirm I want to overwrite this reel's data.")
                if st.form_submit_button("💾 Save Changes") and confirm_edit:
                    
                    final_pl = new_pl if new_status == 'DISPATCHED' else None
                    final_cons = new_consignee if new_status == 'DISPATCHED' else None
                    final_ddate = new_d_date.strftime("%Y-%m-%d") if new_status == 'DISPATCHED' else None
                    final_dtype = new_d_type if new_status == 'DISPATCHED' else None
                    
                    c.execute("UPDATE reels SET bf=%s, gsm=%s, size=%s, weight=%s, status=%s, packing_list_id=%s, consignee=%s, dispatch_date=%s, dispatch_type=%s WHERE reel_no=%s", 
                              (new_bf, new_gsm, new_size, new_weight, new_status, final_pl, final_cons, final_ddate, final_dtype, db_search))
                    conn.commit()
                    st.success("Reel updated successfully!")
                    st.rerun()
            
            with st.form("delete_form"):
                st.error("⚠️ Danger Zone")
                confirm_delete = st.checkbox("I confirm this reel was created by mistake and should be permanently erased.")
                if st.form_submit_button("🗑️ Delete Reel") and confirm_delete:
                    c.execute("DELETE FROM reels WHERE reel_no=%s", (db_search,))
                    conn.commit()
                    st.success("Reel deleted permanently from all history.")
                    st.rerun()
        else:
            st.warning("Reel not found in the currently selected Active Fiscal Year.")

# --- 6. SETTINGS ---
elif menu == "⚙️ Settings":
    st.header("System Settings")
    current_qualities = get_qualities()
    col1, col2 = st.columns(2)
    
    with col1:
        with st.form("add_quality"):
            st.write("**Add New Quality**")
            new_quality = st.text_input("Quality Name")
            if st.form_submit_button("➕ Add") and new_quality:
                try:
                    c.execute("INSERT INTO qualities (name) VALUES (%s)", (new_quality.upper().strip(),))
                    conn.commit()
                    st.success(f"Added {new_quality.upper()}!")
                    st.rerun()
                except psycopg2.IntegrityError:
                    conn.rollback()
                    st.error("This quality already exists.")
                    
    with col2:
        with st.form("delete_quality"):
            st.write("**Delete Existing Quality**")
            quality_to_delete = st.selectbox("Select Quality", current_qualities)
            confirm_del_q = st.checkbox("Confirm Deletion")
            if st.form_submit_button("🗑️ Delete") and confirm_del_q:
                if len(current_qualities) > 1:
                    c.execute("DELETE FROM qualities WHERE name=%s", (quality_to_delete,))
                    conn.commit()
                    st.success(f"Deleted {quality_to_delete}!")
                    st.rerun()
                else:
                    st.error("You must have at least one quality in the system.")
