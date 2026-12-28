import time
from quick_fetch import logger
from quick_fetch.exit_handler import clean_exit
from quick_fetch.macro import run_macro

def run(mode):
    """Main function to run the application"""
    try:
        if mode == "manual":
            import keyboard

            logger.info("Awaiting input... Press ESC to exit.")

            while True:
                event = keyboard.read_event()

                if event.event_type == keyboard.KEY_DOWN:
                    if event.name == "esc":
                        clean_exit()
        elif mode == "automatic":
            run_macro()
            logger.info("Done! Exiting..")
            clean_exit()

    except KeyboardInterrupt:
        logger.info("Quitting due to keyboard interrupt..")
        clean_exit()
