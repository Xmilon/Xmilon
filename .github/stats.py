"""Counts the lines and commits I wrote and puts them into README.md. Needs gh with GH_TOKEN; changes nothing when GitHub fails."""
import json, re, subprocess, sys

# My private repositories, counted by hand on 2026-12-23: the workflow's token cannot see them.
PRIVATE = {"added": 260452, "removed": 36089, "commits": 112, "pull requests": 30}

def ask(query, **values):
    command = ["gh", "api", "graphql", "-f", "query=" + query]
    for name, value in values.items():
        if value is not None: command += ["-F" if isinstance(value, int) else "-f", f"{name}={value}"]
    for _ in range(2):
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode == 0: return json.loads(result.stdout)["data"]
    return None

HISTORY = """query($owner:String!,$name:String!,$me:ID!,$size:Int!,$after:String){repository(owner:$owner,name:$name){
  defaultBranchRef{target{... on Commit{history(first:$size,after:$after,author:{id:$me}){
    pageInfo{hasNextPage endCursor} nodes{oid additions deletions parents{totalCount}}}}}}}}"""

def commits(repo, me):
    owner, name = repo.split("/")
    after, size = None, 50
    while True:
        data = ask(HISTORY, owner=owner, name=name, me=me, size=size, after=after)
        if data is None: # big repositories time out on big pages
            if size == 1: sys.exit(f"GitHub does not answer for {repo}")
            size = max(1, size // 4)
            continue
        branch = data["repository"]["defaultBranchRef"]
        if not branch: return
        page = branch["target"]["history"]
        yield from page["nodes"]
        if not page["pageInfo"]["hasNextPage"]: return
        after = page["pageInfo"]["endCursor"]

def replaced(text, numbers):
    for pattern, number in numbers.items():
        text, count = re.subn(rf"(?m)^([+-] )[\d,]+( {pattern})$", rf"\g<1>{number:,}\2", text)
        if count != 1: sys.exit(f"README.md needs one line with: {pattern}")
    return text

assert replaced("+ 1 commits\n- 2,000 lines removed", {"commits": 1234, "lines removed": 5}) == "+ 1,234 commits\n- 5 lines removed"

data = ask("""{user(login:"Xmilon"){id pullRequests{totalCount}
  repositoriesContributedTo(first:100,contributionTypes:[COMMIT]){nodes{nameWithOwner isPrivate isFork}}
  repositories(first:100,ownerAffiliations:OWNER){nodes{nameWithOwner isPrivate isFork}}}}""")
if data is None: sys.exit("GitHub does not answer")
user, total, seen = data["user"], dict(PRIVATE), set()
for repo in user["repositoriesContributedTo"]["nodes"] + user["repositories"]["nodes"]:
    if repo["isPrivate"] or repo["isFork"]: continue
    for commit in commits(repo["nameWithOwner"], user["id"]):
        # Merges are other commits again, and Sunrise shares its history with the older Horizon repository.
        if commit["parents"]["totalCount"] > 1 or commit["oid"] in seen: continue
        seen.add(commit["oid"])
        total["added"] += commit["additions"]
        total["removed"] += commit["deletions"]
        total["commits"] += 1
total["pull requests"] += user["pullRequests"]["totalCount"]
readme = open("README.md", encoding="utf-8").read()
readme = replaced(readme, {"lines added": total["added"], "lines removed": total["removed"], "commits": total["commits"], "pull requests": total["pull requests"]})
open("README.md", "w", encoding="utf-8").write(readme)
print(total)
