import asyncio,json,sys
from pathlib import Path
import httpx
from scripts.representation_planner import plan_representation
async def main():
    out=Path(sys.argv[1]);question=sys.argv[2]
    async with httpx.AsyncClient(timeout=180,trust_env=False) as client:
        p=await plan_representation(client,question,out=out)
    print(json.dumps(p,indent=2))
if __name__=="__main__":asyncio.run(main())
