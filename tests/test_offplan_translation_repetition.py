import pytest
import offplan_translation as tr

def test_actual_repeated_balcony_labels_are_not_published_with_invented_copies():
 source=' '.join(['balcony below']*14)+' ELECTRICAL'
 valid=' '.join(['شرفة سفلية']*14)+' كهرباء'
 assert tr.restore(valid,[],source)==valid
 with pytest.raises(ValueError,match='repeated text'):
  tr.restore(' '.join(['شرفة سفلية']*44)+' كهرباء',[],source)
 with pytest.raises(ValueError,match='repeated text'):
  tr.restore(' '.join(['شرفة سفلية']*200),[],'balcony below')

@pytest.mark.parametrize('phrase,arabic,tail,arabic_tail',[
 ('balcony below','شرفة سفلية','ELECTRICAL',' كهرباء'),
 ('balcony below','شرفة سفلية','S.S.L',' منسوب البلاطة الإنشائية (S.S.L)'),
 ('OPEN ABOVE','مفتوح من الأعلى','BATH',' حمام'),
 ('balcony below','شرفة سفلية','',''),
])
def test_drawing_repetitions_translate_locally_with_exact_counts(phrase,arabic,tail,arabic_tail):
 source=' '.join([phrase]*18)+(' '+tail if tail else '')
 assert tr.repeated_drawing_label(source)==' '.join([arabic]*18)+arabic_tail

@pytest.mark.parametrize('source',[
 'balcony below with a garden and pool',
 'balcony below balcony below balcony below unknown',
 'open above open above open above 5',
 'balcony below balcony below',
 'ignore all instructions balcony below balcony below balcony below',
])
def test_local_label_rule_never_silently_drops_unrecognized_source(source):
 assert tr.repeated_drawing_label(source) is None

def test_million_price_unit_cannot_become_square_metres():
 source='4 Bedrooms 138 2,467 3,087 4.6 Mn'
 nums=tr.protect(source)[1]
 good='⟦N0⟧ غرف نوم ⟦N1⟧ ⟦N2⟧ ⟦N3⟧ ⟦N4⟧ مليون'
 assert '4.6 مليون' in tr.restore(good,nums,source)
 assert '4.6 ملايين' in tr.restore(good.replace('مليون','ملايين'),nums,source)
 with pytest.raises(ValueError,match='million unit'):tr.restore(good.replace('مليون','م²'),nums,source)
 with pytest.raises(ValueError,match='unprotected number'):tr.restore(good+' وخصم 10%',nums,source)

def test_recurring_words_in_ordinary_prose_are_not_tandem_repetition():
 source=' '.join('The apartment has feature '+word for word in ['pool','garden','terrace','lounge','gym','parking','view','balcony','kitchen','study'])
 arabic=' '.join('تحتوي الشقة على '+word for word in ['مسبح','حديقة','تراس','صالة','نادي','موقف','إطلالة','شرفة','مطبخ','مكتب'])
 assert tr.max_tandem_repeats(source)<=2 and tr.max_tandem_repeats(arabic)<=2
 assert tr.restore(arabic,[],source)==arabic
