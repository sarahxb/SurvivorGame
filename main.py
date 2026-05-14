# This is a sample Python script.

# Press Shift+F10 to execute it or replace it with your code.
# Survival build: run the game from the `project` folder (see project/main.py).


def print_hi(name):
    # Use a breakpoint in the code line below to debug your script.
    print(f'Hi, {name}')  # Press Ctrl+F8 to toggle the breakpoint.


if __name__ == "__main__":
    import os
    import sys

    root = os.path.dirname(os.path.abspath(__file__))
    proj = os.path.join(root, "project")
    if os.path.isdir(proj):
        sys.path.insert(0, proj)
        os.chdir(proj)
        from scene_manager import main as game_main

        game_main()
    else:
        print_hi("PyCharm")
