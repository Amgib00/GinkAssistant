"""
The Gink Python SDK (pip install gink-ai), for the Gink Developer API.

    from gink import Client

    client = Client()                                   # GINK_API_KEY, or the key `gink login` saved
    interaction = client.interactions.create(
        agent="gink-agent",
        input="Plot solar energy growth in my country since 2015 and write slides in HTML",
        environment="remote",
    )
    print(interaction.output_text, interaction.files_changed)

    for event in client.interactions.create(input="...", stream=True):   # live: each step as it happens
        print(event.type, event.data)

    answer = client.chat("What's the weather where I am?")                  # chat, with live information
    print(client.watch("clip.mp4", "Why does my camera look like this?"))   # a video: its frames (ffmpeg), Gink Pro
    reel = client.read_link("https://www.facebook.com/reel/2322629778521786")  # a link: its caption, what it shows
    print(reel.kind, reel.get("author"), reel.get("text"), reel.get("seen"))
    print(client.read_file("budget-2027.xlsx"))                            # a file's text: PDF, Word, Excel, PowerPoint
    site = client.websites.create("A page for Ama's bakery in Accra")       # a website Gink hosts: site.url
    found = client.places.nearby("pharmacies", near="Yaba, Lagos")          # real places, with whether they're open
    print(client.places.map_url(found))                                     # the full map in a browser
    task = client.tasks.create("Give me the top three news stories", every="daily", at="08:00")   # Gink does it daily
    env = client.environments.create(name="notes")
    env.upload("data.csv", open("data.csv", "rb").read())
    print(env.download("report.md").decode())
"""
from .client import (Client, GinkAPIError, Interaction, Environment, Event, artifacts, map_url, maps, schedules_in,
                     screen_image, sources, verify_webhook, video_frames, video_parts)

__all__ = ["Client", "GinkAPIError", "Interaction", "Environment", "Event", "artifacts", "map_url", "maps", "schedules_in",
           "screen_image", "sources", "verify_webhook", "video_frames", "video_parts"]
__version__ = "0.3.29"
