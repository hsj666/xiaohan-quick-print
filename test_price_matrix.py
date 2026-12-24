import unittest
from decimal import Decimal
from pricing import RATE_OPTIONS, initial_rates, rate_value
from printer import _price

class MatrixTests(unittest.TestCase):
    def test_all_eight_prices_and_both_units(self):
        rates = {key: str(i+1)+'.25' for i,(key,_) in enumerate(RATE_OPTIONS)}
        for key, _ in RATE_OPTIONS:
            paper, duplex, color = key.split('_')
            for unit in ('sheet','page'):
                with self.subTest(key=key,unit=unit):
                    p = dict(paper=paper, duplex=duplex, color=color,
                             _pricing=dict(rates=rates,unit=unit,mono='0.20',color='1.00'))
                    self.assertEqual(Decimal(_price(6,4,p)[0]), Decimal(rates[key])*(4 if unit=='sheet' else 6))
                    if duplex == 'duplex':
                        for flip in ('duplexlong','duplexshort'):
                            p['duplex']=flip
                            self.assertEqual(rate_value(p['_pricing'],p),rates[key])
    def test_legacy_and_other_paper(self):
        old={'mono':'0.35','color':'2.50'}
        self.assertEqual(len(initial_rates(old)),8)
        for key,value in initial_rates(old).items():
            self.assertEqual(value,old[key.split('_')[-1]])
        self.assertEqual(rate_value(dict(old,rates={'A4_simplex_mono':'9.00'}),dict(paper='A5',color='mono')), '0.35')
    def test_zero_and_invalid(self):
        p=dict(paper='A4',color='mono',duplex='simplex',_pricing={'rates':{'A4_simplex_mono':'0.00'}})
        self.assertEqual(_price(3,3,p)[0],'0.00')
        for bad in ('NaN','Infinity','-1','abc'):
            p['_pricing']['rates']['A4_simplex_mono']=bad
            self.assertIsNone(_price(3,3,p)[0])

if __name__=='__main__': unittest.main()
