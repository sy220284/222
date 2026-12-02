import unittest,json
from unittest.mock import Mock
from importlib.util import find_spec
from alphastock.bse_roster import decode_page,official_rows,ResponseError

def response(page,code,total=2):
    payload=[{"totalPages":2,"totalElements":total,"number":page,
              "content":[{"xxzqdm":code,"xxzqjc":"样本","fxssrq":"2024-01-02"}]}]
    r=Mock();r.text="callback("+json.dumps(payload)+");";return r

class TestBseRoster(unittest.TestCase):
    @unittest.skipUnless(find_spec("requests"),"optional data dependency")
    def test_parse_and_retry_same_page(self):
        s=Mock();bad=Mock();bad.text=""
        s.post.side_effect=[response(0,"920982"),bad,response(1,"920001")]
        rows=official_rows(s,sleeper=lambda _:None)
        self.assertEqual([r["证券代码"] for r in rows],["920982","920001"])
        self.assertEqual([c.kwargs["data"]["page"] for c in s.post.call_args_list],["0","1","1"])
    @unittest.skipUnless(find_spec("requests"),"optional data dependency")
    def test_duplicate_and_count_change_fail(self):
        for nextpage in (response(1,"920982"),response(1,"920001",3)):
            s=Mock();s.post.side_effect=[response(0,"920982"),nextpage]
            with self.assertRaises(ValueError):official_rows(s,sleeper=lambda _:None)
    def test_malformed_and_empty_reject(self):
        for data in ("","<html>error</html>","callback([invalid]);"):
            with self.assertRaises(ResponseError):decode_page(data)
        self.assertEqual(decode_page(response(0,"920982").text)["totalPages"],2)
