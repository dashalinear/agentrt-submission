"""Independent percentile and cohort checks on the historical regression fixture."""
from collections import Counter
import csv
from pathlib import Path
import statistics
import unittest

from experiments import part3_audit, report_data


class TestAnalysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = Path(__file__).resolve().parents[1]/'results'/'raw'
        cls.data = report_data.load(str(base))
        with (base/'load_jobs.csv').open(encoding='utf-8-sig') as file:
            cls.jobs = list(csv.DictReader(file))

    def test_wait_sample_is_exactly_one_per_successful_job(self):
        self.assertEqual(len(self.data['groups']), 18)
        for group in self.data['groups']:
            ok = [j for j in self.jobs if j['state']=='SUCCEEDED' and
                  all(j[k]==group[k] for k in ('policy','tenant','job_class'))]
            waits = [float(j['wait_total_v']) for j in ok]
            self.assertEqual(len({(r['seed'],r['job_id']) for r in ok}), group['n'])
            self.assertEqual(group['n']+group['expired'],group['admitted'])
            self.assertEqual(Counter(int(j['seed']) for j in ok),
                             {m['seed']:m['n'] for m in group['per_seed']})
            self.assertEqual(statistics.median(waits), group['p50'])
            q = statistics.quantiles(waits,n=100,method='inclusive')[94]
            self.assertAlmostEqual(q,group['p95'])
            self.assertAlmostEqual(q,part3_audit.stats(waits)['p95_v'])

    def test_queued_expiry_uses_actual_exit(self):
        iso = next(r for r in self.data['per_policy'] if r['policy']=='drr_iso')
        self.assertAlmostEqual(iso['max_oldest_job_age'],200.0722)
        self.assertAlmostEqual(iso['max_wait'],189.8981)

    def test_cluster_resampling_keeps_seeds_paired(self):
        x = [[k,k+0.5] for k in range(5)]
        left = part3_audit.boot(x)
        right = part3_audit.boot([[k+1 for k in g] for g in x])
        self.assertEqual(len(left),5**5)
        for a,b in zip(left,right):
            self.assertAlmostEqual(b-a,1)
