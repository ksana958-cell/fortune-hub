"""Validate and restore SQLite backup to a NEW offline file; never overwrite a running database."""
import argparse, sqlite3, os
from pathlib import Path

def restore(source, dest):
    source=Path(source).resolve();dest=Path(dest).resolve()
    if not source.is_file() or source==dest or dest.exists() or any(Path(str(dest)+s).exists() for s in ('-wal','-shm','-journal')):raise ValueError('Use an existing backup and a new destination, outside the running database.')
    dest.parent.mkdir(parents=True,exist_ok=True)
    src=sqlite3.connect(source.as_uri()+'?mode=ro',uri=True);out=None;created=False
    try:
        if src.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:raise ValueError('Backup integrity check failed')
        if not src.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='f42_users'").fetchone():raise ValueError('Not a Fortune Hub Foundation backup')
        fd=os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd);created=True
        out=sqlite3.connect(dest);src.backup(out)
        if out.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:raise ValueError('Restored database integrity check failed')
        for table in ('f42_users','f42_items','f42_ratings','f42_media','f42_steam','f44_destiny','f442_events','f442_destiny_backups','r45_profile','r45_entities','r45_aliases','r45_names','r45_review','r45_audit','r45_seasons','r45_xp','r45_wallet','r45_awards','r45_inventory','r45_quests','r45_perfect','r45_redirects','r45_voids'):
            if src.execute('SELECT 1 FROM sqlite_master WHERE name=?',(table,)).fetchone():
                if src.execute(f'SELECT COUNT(*) FROM {table}').fetchone()!=out.execute(f'SELECT COUNT(*) FROM {table}').fetchone():raise ValueError('Row count mismatch: '+table)
        if out.execute("SELECT 1 FROM sqlite_master WHERE name='r45_profile'").fetchone():
            import json
            for uid,loadout,presets in out.execute('SELECT uid,loadout,presets FROM r45_profile'):
                owned={i for i, in out.execute('SELECT item FROM r45_inventory WHERE uid=?',(uid,))}
                if any(i and i not in owned for i in json.loads(loadout).values()):raise ValueError('RPG loadout ownership mismatch')
                if any(i and i not in owned for v in json.loads(presets).values() for i in v.values()):raise ValueError('RPG preset ownership mismatch')
    except BaseException:
        if out:out.close();out=None
        if created:dest.unlink(missing_ok=True)
        raise
    finally:
        if out:out.close()
        src.close()
    return dest

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('backup');p.add_argument('new_file');args=p.parse_args();print('Verified restored copy:',restore(args.backup,args.new_file))
