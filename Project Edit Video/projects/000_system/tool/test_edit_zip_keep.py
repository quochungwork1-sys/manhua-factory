"""Edited ZIP never loses an earlier edit; an edit not yet saved is found again. No render."""
import json,tempfile,unittest
from pathlib import Path
import edit_zip as ez


def manifest(sha,videos):return json.dumps({'edit':{'sha256':sha,'videos':videos}}).encode()


class Keep(unittest.TestCase):
    def setUp(self):
        self.v={'id':'video-002','job':'videos/video-002/job.json','thumbnail':'videos/video-002/thumbnail.json'}
        self.old={'manifest.json':manifest('abc',{'video-002':'videos/video-002/edit.json','video-009':'videos/video-009/edit.json'}),
                  'videos/video-002/edit.json':b'E2','videos/video-002/edit/t-1.json':b'P2',
                  'videos/video-002/job.json':b'JOB-EDITED','videos/video-002/thumbnail.json':b'THUMB-EDITED'}

    def test_same_original_only(self):
        self.assertEqual(ez.earlier_edits(self.old,{'sha256':'abc'}),{'video-002':'videos/video-002/edit.json'},'thành viên không có trong ZIP thì bỏ')
        self.assertEqual(ez.earlier_edits(self.old,{'sha256':'khac'}),{},'ZIP edit của ZIP gốc khác thì không lấy')
        self.assertEqual(ez.earlier_edits({'manifest.json':b'{'},{'sha256':'abc'}),{})
        self.assertEqual(ez.earlier_edits({},{'sha256':'abc'}),{})

    def test_carry_over(self):
        files={'videos/video-002/job.json':b'JOB-RAW','videos/video-002/thumbnail.json':b'THUMB-RAW','videos/video-002/edit/la.json':b'X','videos/video-001/job.json':b'J1'}
        self.assertTrue(ez.carry_over(files,self.old,self.v,'videos/video-002/edit.json'))
        self.assertEqual(files['videos/video-002/job.json'],b'JOB-EDITED');self.assertEqual(files['videos/video-002/thumbnail.json'],b'THUMB-EDITED')
        self.assertEqual(files['videos/video-002/edit.json'],b'E2');self.assertEqual(files['videos/video-002/edit/t-1.json'],b'P2')
        self.assertNotIn('videos/video-002/edit/la.json',files);self.assertEqual(files['videos/video-001/job.json'],b'J1')

    def test_carry_over_needs_plan(self):
        old=dict(self.old);old.pop('videos/video-002/job.json');files={'videos/video-002/job.json':b'JOB-RAW'}
        self.assertFalse(ez.carry_over(files,old,self.v,'videos/video-002/edit.json'));self.assertEqual(files,{'videos/video-002/job.json':b'JOB-RAW'})

    def test_unsaved(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);queued=[]
            for n,(done,edit) in enumerate([(True,True),(True,False),(False,True)]):
                video=root/'projects/truyen/videos'/f'v{n}';(video/'edit').mkdir(parents=True);(video/'job.json').write_text('{}')
                if edit:(video/'edit/edit.json').write_text('{}')
                queued.append({'id':f'v{n}','path':f'projects/truyen/videos/v{n}/job.json','ok':done})
            found=list(ez.unsaved(root,queued,{},lambda row,q:q['ok']))
            self.assertEqual([q['id'] for q,_,_ in found],['v0'],'chỉ video đã xuất mà còn bản chỉnh chưa ghi')


if __name__=='__main__':unittest.main()
