"""Draft content for the local tester only. No live or provider dependencies."""

LANGUAGES = {'en':'English','pcm':'Nigerian Pidgin','ha':'Hausa','yo':'Yoruba','ig':'Igbo'}
NAMES = {
    'Corn_Common_Rust':'Common Rust',
    'Corn_Gray_Leaf_Spot':'Gray Leaf Spot',
    'Corn_Northern_Leaf_Blight':'Northern Leaf Blight',
    'Corn_Northern_Leaf_Spot':'Northern Leaf Spot',
}
HEALTHY = 'Corn_Healthy'

# Maintain one scientific reference name across languages. All copy needs review.
COPY = {
    'en': {
        'possible':'Possible {name}',
        'Corn_Common_Rust':'Look for small, raised spots that leave reddish-brown powder on your fingers.',
        'Corn_Gray_Leaf_Spot':'Look for grey or brown rectangular patches between the lines on the leaf.',
        'Corn_Northern_Leaf_Blight':'Look for long grey-green or brown patches that narrow at both ends.',
        'Corn_Northern_Leaf_Spot':'Look for small brown patches. Some may have a dark border.',
        'action':'Check nearby maize plants. Show a close-up and a photo of the whole plant to an agricultural extension officer before choosing treatment.',
        'healthy':'This leaf looks healthy in the photo.',
        'monitor':'Check the other leaves too. If you see damage, photograph that area.',
        'uncertain':'We cannot identify the problem from this photo.',
        'retake':'Photograph one whole maize leaf in daylight. Take a second photo close to any spots.',
    },
    'pcm': {
        'possible':'E fit be {name}',
        'Corn_Common_Rust':'Check for small bumps wey fit leave red-brown powder for your finger.',
        'Corn_Gray_Leaf_Spot':'Check for grey or brown marks wey get four corners between the lines for the leaf.',
        'Corn_Northern_Leaf_Blight':'Check for long grey-green or brown marks wey narrow for both ends.',
        'Corn_Northern_Leaf_Spot':'Check for small brown marks. Some fit get dark edge.',
        'action':'Check other maize plants wey dey near am. Show farm extension officer one close picture and one picture of the whole plant before you choose treatment.',
        'healthy':'This maize leaf look healthy for this picture.',
        'monitor':'Check the other leaves too. If you see any damage, snap that place.',
        'uncertain':'We no fit tell wetin dey wrong from this picture.',
        'retake':'Snap one whole maize leaf for daylight. If you see spots, move close and snap dem too.',
    },
    'ha': {
        'possible':'Mai yiwuwa cutar {name} ce',
        'Corn_Common_Rust':'Duba ko akwai ƙananan kuraje da ke barin garin ja mai ruwan kasa a yatsunka.',
        'Corn_Gray_Leaf_Spot':'Duba ko akwai tabo masu kusurwa huɗu, masu launin toka ko ruwan kasa a tsakanin jijiyoyin ganyen.',
        'Corn_Northern_Leaf_Blight':'Duba ko akwai dogayen tabo masu launin toka da kore ko ruwan kasa, masu siriri a ƙarshen biyu.',
        'Corn_Northern_Leaf_Spot':'Duba ko akwai ƙananan tabo masu launin ruwan kasa. Wasu suna da duhun gefe.',
        'action':'Duba sauran masarar da ke kusa. Nuna wa jami’in wayar da kan manoma hoton tabon daga kusa da hoton shukar gaba ɗaya kafin zaɓen magani.',
        'healthy':'Ganyen masarar nan yana kama da mai lafiya a hoton.',
        'monitor':'Duba sauran ganyen ma. Idan ka ga lalacewa, ɗauki hoton wurin.',
        'uncertain':'Ba mu iya gane matsalar daga wannan hoton ba.',
        'retake':'Ɗauki hoton ganyen masara guda ɗaya gaba ɗaya da hasken rana. Idan akwai tabo, ɗauki hotonsa daga kusa.',
    },
    'yo': {
        'possible':'Ó lè jẹ́ àrùn {name}',
        'Corn_Common_Rust':'Wo bóyá àwọn kókó kéékèèké wà tí ó ń fi erùpẹ̀ pupa aláwọ̀ búrẹ́dì sí ìka rẹ.',
        'Corn_Gray_Leaf_Spot':'Wo bóyá àwọn àmì onígun mẹ́rin aláwọ̀ eérú tàbí búrẹ́dì wà láàárín àwọn iṣan ewé náà.',
        'Corn_Northern_Leaf_Blight':'Wo bóyá àwọn àmì gígùn aláwọ̀ ewé tí ó dà pọ̀ mọ́ eérú tàbí búrẹ́dì wà tí óóró ní ẹ̀gbẹ́ méjèèjì.',
        'Corn_Northern_Leaf_Spot':'Wo bóyá àwọn àmì kéékèèké aláwọ̀ búrẹ́dì wà. Etí díẹ̀ lára wọn lè dúdú.',
        'action':'Ṣàyẹ̀wò àwọn àgbàdo tó wà nítòsí. Fi àwòrán àmì náà láti nítòsí àti àwòrán gbogbo igi àgbàdo náà han òṣìṣẹ́ ìmọ̀ràn iṣẹ́ àgbẹ̀ kí o tó yan ìtọ́jú.',
        'healthy':'Ewé àgbàdo yìí dà bí èyí tí ara rẹ̀ dá ní àwòrán yìí.',
        'monitor':'Ṣàyẹ̀wò àwọn ewé yòókù. Tí o bá rí ibi tó bà jẹ́, ya àwòrán rẹ̀.',
        'uncertain':'A kò lè dá ìṣòro náà mọ̀ láti inú àwòrán yìí.',
        'retake':'Ya àwòrán odindi ewé àgbàdo kan ní ìmọ́lẹ̀ ọjọ́. Tí àmì bá wà, tún ya àwòrán rẹ̀ láti nítòsí.',
    },
    'ig': {
        'possible':'Ọ nwere ike ịbụ ọrịa {name}',
        'Corn_Common_Rust':'Lelee ma è nwere obere ntụpọ ndị pụtara elu na-ahapụ ntụ uhie na aja aja n’aka gị.',
        'Corn_Gray_Leaf_Spot':'Lelee ma è nwere ntụpọ nwere akụkụ anọ, na-acha ntụ ma ọ bụ aja aja n’etiti ahịrị akwụkwọ ahụ.',
        'Corn_Northern_Leaf_Blight':'Lelee ma è nwere ogologo ntụpọ na-acha akwụkwọ ndụ gwakọtara na ntụ ma ọ bụ aja aja, ndị dị warara na nsọtụ abụọ.',
        'Corn_Northern_Leaf_Spot':'Lelee ma è nwere obere ntụpọ na-acha aja aja. Ụfọdụ nwere ike ịgba oji n’akụkụ.',
        'action':'Lelee osisi ọka ndị dị nso. Gosi onye ndụmọdụ ọrụ ugbo foto ntụpọ ahụ e sere nso na foto osisi ọka ahụ dum tupu ị họrọ ọgwụgwọ.',
        'healthy':'Akwụkwọ ọka a yiri nke dị mma na foto a.',
        'monitor':'Lelee akwụkwọ ndị ọzọ. Ọ bụrụ na ị hụ ebe mebiri emebi, see foto ya.',
        'uncertain':'Anyị enweghị ike ịmata nsogbu ahụ na foto a.',
        'retake':'See foto otu akwụkwọ ọka dum n’ìhè ehihie. Ọ bụrụ na ntụpọ dị, see foto ya nso.',
    },
}


def message(code, language):
    text = COPY[language]
    if code in NAMES:
        return dict(title=text['possible'].format(name=NAMES[code]), description=text[code], action=text['action'])
    if code==HEALTHY:
        return dict(title=text['healthy'],description='',action=text['monitor'])
    return dict(title=text['uncertain'],description='',action=text['retake'])


def preview(results):
    primary = results[1]
    secondary = results[0]
    code = primary.get('disease_code') if primary.get('status')=='likely' else None
    conflict = secondary.get('status')=='likely' and secondary.get('disease_code')!=code
    if conflict or code not in (*NAMES,HEALTHY):
        code = None
    return dict(model='Round 6',disease_code=code,review_required=True,release_approved=False,
                messages={lang:message(code,lang) for lang in LANGUAGES})
