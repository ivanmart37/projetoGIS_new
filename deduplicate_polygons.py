import sqlite3

def deduplicate_ins_polygons(db_path):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    
    print(f"Connecting to {db_path}...")
    
    # 1. Get count before
    c.execute("SELECT COUNT(*) FROM INS_POLYGONS")
    count_before = c.fetchone()[0]
    print(f"Total rows before: {count_before}")
    
    # 2. Identify duplicate groups (ins_id is not null and not empty)
    c.execute("""
        SELECT ins_id, COUNT(*) as cnt 
        FROM INS_POLYGONS 
        WHERE ins_id IS NOT NULL AND ins_id != '' 
        GROUP BY ins_id 
        HAVING cnt > 1
    """)
    duplicate_groups = c.fetchall()
    print(f"Found {len(duplicate_groups)} duplicate ins_id groups.")
    
    fids_to_delete = []
    
    for ins_id, count in duplicate_groups:
        # Fetch all records for this ins_id
        # We want to keep the one with id_bdit filled OR the one with smaller fid
        c.execute("""
            SELECT fid, id_bdit 
            FROM INS_POLYGONS 
            WHERE ins_id = ?
        """, (ins_id,))
        rows = c.fetchall()
        
        # Priority logic:
        # 1. id_bdit is not None and not empty string
        # 2. Smaller fid
        # Sort key: (is_id_bdit_missing, fid)
        # where is_id_bdit_missing is 0 if filled, 1 if missing
        sorted_rows = sorted(rows, key=lambda x: (
            0 if x[1] and str(x[1]).strip() != "" else 1,
            x[0]
        ))
        
        # First one is the winner
        winner_fid = sorted_rows[0][0]
        to_delete = [r[0] for r in sorted_rows[1:]]
        fids_to_delete.extend(to_delete)
        
        # Optional: logging for some cases
        if count > 5:
             print(f"  ins_id '{ins_id}': Keeping fid {winner_fid}, deleting {len(to_delete)} others")

    if not fids_to_delete:
        print("No duplicates found to delete (matching the criteria).")
        conn.close()
        return

    print(f"Total records to delete: {len(fids_to_delete)}")
    
    # 3. Perform Deletion
    # Using small batches for very large fids_to_delete list if needed, 
    # but here it seems manageable.
    c.execute(f"DELETE FROM INS_POLYGONS WHERE fid IN ({','.join(map(str, fids_to_delete))})")
    
    # 4. Get count after
    c.execute("SELECT COUNT(*) FROM INS_POLYGONS")
    count_after = c.fetchone()[0]
    print(f"Total rows after: {count_after}")
    print(f"Rows removed: {count_before - count_after}")
    
    conn.commit()
    conn.close()
    print("Deduplication completed successfully.")

if __name__ == "__main__":
    deduplicate_ins_polygons("gis_database.gpkg")
