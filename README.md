# Pumping optimization

We compare pump configurations to reduce electricity cost while maintaining the required water flow and pressure.

| Folder | What belongs here |
| --- | --- |
| [notebooks](notebooks/) | Experiments and validation examples |
| [docs](docs/) | Assumptions, design notes and test results |
| [src](src/) | Reusable Python code |

Start with [the energy example](notebooks/energy.ipynb) and its [assumptions](docs/energy.md). Use a Python 3 notebook kernel. The calculation uses only the standard library.

## Share your work

Clone once and enter the repository.

    git clone https://github.com/Voxvertex-Solutions/pumping-optimization.git
    cd pumping-optimization

For each task, start a separate branch from the latest main. Replace the example branch name and file path with your own.

    git switch main
    git pull --ff-only
    git switch -c bisma/hydraulic-baseline
    # Make your changes, then review and stage your files.
    git status
    git add notebooks/hydraulic-baseline.ipynb
    git diff --cached --stat
    git commit -m "Add hydraulic baseline example"
    git push -u origin HEAD

Open a pull request into main. Describe what changed, how to run it and what you verified. Keep credentials and private plant data out of Git.
