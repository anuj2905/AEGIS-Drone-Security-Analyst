import json
from app.database import init,add_session,add_observation,session,observations,alerts
def test_empty_database(tmp_path):
 p=tmp_path/"db.sqlite"; init(p)
 assert session("missing",p) is None and observations("missing",p)==[] and alerts("missing",p)==[]
def test_sessions_isolated(tmp_path):
 p=tmp_path/"db.sqlite"; init(p)
 add_session(("x","x.mp4","x.mp4",2,25,50,"completed","now"),p)
 add_session(("y","y.mp4","y.mp4",2,25,50,"completed","now"),p)
 add_observation(("x",0,0,"Tree visible",json.dumps(["tree"]),.9),p)
 assert len(observations("x",p))==1 and observations("y",p)==[]
