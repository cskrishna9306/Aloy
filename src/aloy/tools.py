# Import standard packages
import base64
import re
from uuid import uuid4
import requests

# Import custom modules
from src.aloy.config import config
from src.aloy.utils import gh_headers, trim_todos


def fetch_todos(paths: list[str] | None = config.GH_TODO_REPO_PATHS) -> dict[str, str]:
    """
    Routine responsible for fetching my TODOs from my private repo.

    Args:
        paths (list[str]): A list of paths to the TODO files in the repo

    Returns:
        dict[str, str]: key-value pairs of the different TODOs and the TODOs

    Raises:
        Exception: If any error is encountered while fetching the TODOs from GH
    """
    try:
        # This routine will be hardcoded for now to keep it simple
        # Future iterations MIGHT include universal traversal of a GH repo
        todos: dict[str, str] = {}

        # Iterate over all the provided paths
        for path in paths:
            try:
                response = requests.get(
                    f"{config.GH_REPO_API_URL}/contents/{path}",
                    headers=gh_headers(),
                    timeout=5,
                )
                response.raise_for_status()

                # Update our local TODOs dictionary with the new content
                todos[path] = base64.b64decode(response.json()["content"]).decode("utf-8")

                # TODO: Here we make sure to exclude any completed TODOs marked either by [x]
                # or enclosed ~~
                todos[path] = trim_todos(todos[path])

            except Exception as e:
                raise Exception(f"Error: Ran into an error while fetching TODO at {path} - {e}")

        return todos

    except Exception as e:
        # Catch any misc exceptions and return as is
        raise Exception(f"Error: Ran into an error while fetching TODOs from GH - {e}")


def update_todos(todo: str, todo_category: str) -> bool:
    """
    Routine responsible for augmenting the category file w/ the provided TODO.
    This routine is responsible for creating a new branch, committing the TODO to the new branch, and opening a PR.

    Args:
        todo (str): The (already rephrased) TODO to add
        todo_category (str): The TODO category file to update

    Returns:
        bool: True if the update was successful, False otherwise

    Raises:
        Exception: If any error is encountered while updating the TODOs
    """
    try:
        # Fetch the current contents + sha of the target category file
        get_response = requests.get(
            f"{config.GH_REPO_API_URL}/contents/{todo_category}",
            headers=gh_headers(),
            timeout=5,
        )
        get_response.raise_for_status()
        payload = get_response.json()
        file_sha = payload["sha"]
        current_content = base64.b64decode(payload["content"]).decode("utf-8")

        # Append the new TODO as a checkbox item at the end of the list
        updated_content = current_content.rstrip("\n") + f"\n- [ ] {todo}\n"

        # Resolve the latest commit sha on the default branch
        ref_response = requests.get(
            f"{config.GH_REPO_API_URL}/git/ref/heads/{config.GH_DEFAULT_BRANCH}",
            headers=gh_headers(),
            timeout=5,
        )
        ref_response.raise_for_status()
        base_sha = ref_response.json()["object"]["sha"]

        # Create a new branch off of the default branch to hold this change
        branch_name = f"aloy/add-todo-{uuid4().hex[:8]}"
        branch_response = requests.post(
            f"{config.GH_REPO_API_URL}/git/refs",
            headers=gh_headers(),
            json={"ref": f"refs/heads/{branch_name}", "sha": base_sha},
            timeout=5,
        )
        branch_response.raise_for_status()

        # Commit the updated file content to the new branch
        commit_response = requests.put(
            f"{config.GH_REPO_API_URL}/contents/{todo_category}",
            headers=gh_headers(),
            json={
                "message": f"Add TODO: {todo}",
                "content": base64.b64encode(updated_content.encode("utf-8")).decode("utf-8"),
                "sha": file_sha,
                "branch": branch_name,
            },
            timeout=5,
        )
        commit_response.raise_for_status()

        # Finally, open a PR from the new branch into the default branch
        pr_response = requests.post(
            f"{config.GH_REPO_API_URL}/pulls",
            headers=gh_headers(),
            json={
                "title": f"Add TODO: {todo}",
                "head": branch_name,
                "base": config.GH_DEFAULT_BRANCH,
                "body": f"Adding new TODO to `{todo_category}`:\n\n- [ ] {todo}",
            },
            timeout=5,
        )
        pr_response.raise_for_status()

        return True

    except Exception as e:
        # Catch any misc exceptions
        raise Exception(f"Error: Ran into an error while updating the TODOs - {e}")

def cross_off(content: str, todo: str) -> str:
    """
    Routine responsible for crossing off a single open TODO in a category file's contents.
    Only the matching line changes; every other character of the file is left as is.

    Args:
        content (str): The raw contents of the category file
        todo (str): The TODO's text exactly as written in the file, without the leading "- [ ] "

    Returns:
        str: The file contents w/ that TODO's line rewritten as "- [x] <todo>"

    Raises:
        ValueError: If the TODO doesn't appear as exactly one open item in the file
    """
    # An open item is "- [ ] <todo>" or a plain "- <todo>" bullet, at any indentation
    pattern = re.compile(rf"^(?P<indent>\s*)[-*+] (?:\[ \] )?{re.escape(todo.strip())}\s*$")

    # keepends=True preserves the file's own line endings, including the trailing newline
    lines = content.splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines) if pattern.match(line.rstrip("\r\n"))]

    if len(matches) != 1:
        raise ValueError(f"Expected exactly one open TODO \"{todo}\", found {len(matches)}")

    i = matches[0]
    line = lines[i]
    ending = line[len(line.rstrip("\r\n")):]
    indent = pattern.match(line.rstrip("\r\n")).group("indent")
    lines[i] = f"{indent}- [x] {todo.strip()}{ending}"

    return "".join(lines)


def resolve_todos(todo: str, todo_category: str) -> bool:
    """
    Routine responsible for crossing off the given TODO in the provided category.
    This routine is responsible for creating a new branch, committing the change to the new branch, and opening a PR.

    Args:
        todo (str): The TODO's text exactly as written in the file, without the leading "- [ ] "
        todo_category (str): The category file the TODO lives in

    Returns:
        bool: True if the TODO was resolved successfully

    Raises:
        Exception: If any error is encountered while resolving the TODO
    """
    try:
        # Fetch the current contents + sha of the target category file
        get_response = requests.get(
            f"{config.GH_REPO_API_URL}/contents/{todo_category}",
            headers=gh_headers(),
            timeout=5,
        )
        get_response.raise_for_status()
        payload = get_response.json()
        file_sha = payload["sha"]
        current_content = base64.b64decode(payload["content"]).decode("utf-8")

        # Cross off the TODO in code, before touching GH, so a bad match never reaches a branch or PR
        updated_content = cross_off(current_content, todo)

        # Resolve the latest commit sha on the default branch
        ref_response = requests.get(
            f"{config.GH_REPO_API_URL}/git/ref/heads/{config.GH_DEFAULT_BRANCH}",
            headers=gh_headers(),
            timeout=5,
        )
        ref_response.raise_for_status()
        base_sha = ref_response.json()["object"]["sha"]

        # Create a new branch off of the default branch to hold this change
        branch_name = f"aloy/resolve-todo-{uuid4().hex[:8]}"
        branch_response = requests.post(
            f"{config.GH_REPO_API_URL}/git/refs",
            headers=gh_headers(),
            json={"ref": f"refs/heads/{branch_name}", "sha": base_sha},
            timeout=5,
        )
        branch_response.raise_for_status()

        # Commit the updated file content to the new branch
        commit_response = requests.put(
            f"{config.GH_REPO_API_URL}/contents/{todo_category}",
            headers=gh_headers(),
            json={
                "message": f"Resolve TODO: {todo}",
                "content": base64.b64encode(updated_content.encode("utf-8")).decode("utf-8"),
                "sha": file_sha,
                "branch": branch_name,
            },
            timeout=5,
        )
        commit_response.raise_for_status()

        # Finally, open a PR from the new branch into the default branch
        pr_response = requests.post(
            f"{config.GH_REPO_API_URL}/pulls",
            headers=gh_headers(),
            json={
                "title": f"Resolve TODO: {todo}",
                "head": branch_name,
                "base": config.GH_DEFAULT_BRANCH,
                "body": f"Crossing off TODO in `{todo_category}`:\n\n- [x] {todo}",
            },
            timeout=5,
        )
        pr_response.raise_for_status()

        return True

    except Exception as e:
        # Catch any misc exceptions
        raise Exception(f"Error: Ran into an error while resolving the TODO: {todo} - {e}")
