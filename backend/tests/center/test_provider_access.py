import csv
from dataclasses import replace
from pathlib import Path
import sqlite3
import tempfile
import unittest

from pfrt.datasets.local_tabular import CsvProvider, SqliteProvider
from pfrt.datasets.provider import Authorization
from pfrt.datasets.provider_access import (UsageEvidence, UsagePolicy, ProviderAccess,
                                            check_provider, describe_providers)
from pfrt.datasets.registry import DataRequest, ProviderRegistry

REQUEST=DataRequest('daily',('SYN',),'2024-01-01','2024-01-05',batch_size=1)


class ProviderAccessTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name).resolve()
        self.csv=self.root/'bars.csv'
        self.csv.write_text('instrument_id,trade_date,close\nSYN,2024-01-02,10\nSYN,2024-01-03,11\nOTHER,2024-01-03,12\n')
        self.db=self.root/'bars.sqlite'
        with sqlite3.connect(self.db) as db:
            db.execute('CREATE TABLE bars(id INTEGER PRIMARY KEY,instrument_id TEXT,trade_date TEXT,close TEXT)')
            db.executemany('INSERT INTO bars VALUES(?,?,?,?)',[(1,'SYN','2024-01-02','10'),(2,'SYN','2024-01-03','11'),(3,'OTHER','2024-01-03','12')])
        self.registry=ProviderRegistry(synthetic=True)
        for name,cls,path in [('csv',CsvProvider,self.csv),('sqlite',SqliteProvider,self.db)]:
            auth=Authorization(name,'project-test-only',('daily',),verified=True,synthetic=True)
            self.registry.register(cls(path,auth,'daily','1d'),capabilities={('daily','1d')},purposes={'read'})
        self.evidence=[UsageEvidence(n,'daily','read_local','a'*64,'operator','APPROVED') for n in ('csv','sqlite')]
        self.policy=UsagePolicy(self.evidence)
        self.entries={n:(n.upper(),{('daily','1d')}) for n in ('csv','sqlite')}

    def test_two_access_modes_paginate_without_mutating(self):
        before=(self.csv.read_bytes(),self.db.read_bytes())
        events=[];access=ProviderAccess(self.registry,self.policy,log=events.append)
        for name in ('csv','sqlite'):
            pages=list(access.batches(name,REQUEST))
            self.assertEqual([r['close'] for p in pages for r in p.records],['10','11'])
            self.assertEqual(check_provider((self.registry,self.policy,self.entries),name)['status'],'AVAILABLE')
        self.assertEqual(before,(self.csv.read_bytes(),self.db.read_bytes()))
        self.assertTrue(all(set(e)=={'provider','dataset','records','event'} for e in events))

    def test_scoped_evidence_denies_expiry_conflict_and_other_uses(self):
        e=self.evidence[0]
        for entries in ([],[replace(e,status='REVOKED')],[replace(e,expires_at='2000-01-01T00:00:00Z')],[e,e]):
            policy=UsagePolicy(entries)
            with self.assertRaises(PermissionError):list(ProviderAccess(self.registry,policy).batches('csv',REQUEST))
        self.assertFalse(self.policy.allowed('csv','daily','cloud_sync'))
        self.assertFalse(self.policy.allowed('csv','other','read_local'))
        self.assertFalse(self.policy.allowed('csv','daily','ai_process'))
        self.assertTrue(all(x['health']=='CONFIGURED' for x in describe_providers(self.registry,self.policy,self.entries)))

    def test_cancel_limit_and_source_change(self):
        access=ProviderAccess(self.registry,self.policy,max_pages=1)
        with self.assertRaisesRegex(RuntimeError,'CANCELLED'):
            list(access.batches('csv',REQUEST,cancelled=lambda:True))
        with self.assertRaisesRegex(RuntimeError,'PAGE_LIMIT'):list(access.batches('sqlite',REQUEST))
        pages=ProviderAccess(self.registry,self.policy).batches('csv',REQUEST)
        next(pages)
        self.csv.write_text('changed')
        with self.assertRaisesRegex(RuntimeError,'FETCH_FAILED'):next(pages)
        self.assertEqual(check_provider((self.registry,self.policy,self.entries),'csv')['status'],'UNAVAILABLE')

    def test_symlink_rejected(self):
        link=self.root/'link';link.symlink_to(self.csv)
        with self.assertRaises(ValueError):CsvProvider(link,Authorization('csv','project-test-only',('daily',),True,True),'daily','1d')

    def test_scope_and_sqlite_key_contract(self):
        provider=SqliteProvider(self.db,Authorization('sqlite','project-test-only',('daily',),True,True),'daily','1d')
        with self.assertRaisesRegex(ValueError,'SOURCE_SCOPE'):
            provider.fetch_page(replace(REQUEST,dataset='other'))
        with sqlite3.connect(self.db) as db:
            db.execute('INSERT INTO bars VALUES(?,?,?,?)',(-1,'SYN','2024-01-01','0'))
        provider=SqliteProvider(self.db,provider.authorization,'daily','1d')
        rows,cursor=provider.fetch_page(REQUEST)
        self.assertEqual((rows[0]['id'],cursor),(-1,'-1'))
        rows,_=provider.fetch_page(replace(REQUEST,cursor=cursor))
        self.assertEqual(rows[0]['id'],1)
        bad=self.root/'bad.sqlite'
        with sqlite3.connect(bad) as db:
            db.execute('CREATE TABLE bars(id INTEGER,instrument_id TEXT,trade_date TEXT)')
        invalid=SqliteProvider(bad,provider.authorization,'daily','1d')
        with self.assertRaisesRegex(ValueError,'SOURCE_SCHEMA'):invalid.fetch_page(REQUEST)

    def test_cancel_inside_csv_scan(self):
        provider=CsvProvider(self.csv,Authorization('csv','project-test-only',('daily',),True,True),'daily','1d')
        with self.assertRaisesRegex(RuntimeError,'CANCELLED'):
            provider.fetch_page_cancelled(REQUEST,lambda:True)
