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
        for table in ('f42_users','f42_items','f42_ratings','f42_media','f42_steam','f44_destiny','f442_events','f442_destiny_backups'):
            if src.execute('SELECT 1 FROM sqlite_master WHERE name=?',(table,)).fetchone():
                if src.execute(f'SELECT COUNT(*) FROM {table}').fetchone()!=out.execute(f'SELECT COUNT(*) FROM {table}').fetchone():raise ValueError('Row count mismatch: '+table)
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
