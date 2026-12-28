# AI check on the hand labels (gemini-3.5-flash-lite)

110 of 110 terms answered. Pass = at least 40% of noise rejected and at most 5% of real trends lost.

| reject | noise rejected | real or too_late lost | pass |
|---|---:|---:|---|
| filler | 21 of 57 | 1 of 70 | no |
| filler + kind | 37 of 57 | 21 of 70 | no |

**filler** loses: unbox. Noise left: aesthetic plushie, archive, british royalty, character aesthetic, cinnamon, cranberry, drop plushie, fotomontag, frankievalli, handsholdinghands, holidaygrumpyasong, holidaysweetsamovie, horrible december, ice cream, internet friends, lancehenriksen, mcp, monochromemonday, monsterdon, muffinanevent, pastries, pastry, pdf, pies, pinterest sees, plushie color, plushie colour, pumpkin pie, silentsunday, simulator, skincare routine, ssh, wholesome snack, wintersonnenwende, wishlist, yarn.

**filler + kind** loses: amigurumi, big squishy, coding agent, coding agents, collectible card, crypto, cryptography, data center, encryption, gamedev, gpu, horror game, post-quantum cryptography, prompt, pumpkin, satellites, serum, stuffing, thanksgiving dessert, unbox, vtuber. Noise left: archive, fotomontag, frankievalli, handsholdinghands, holidaygrumpyasong, holidaysweetsamovie, horrible december, internet friends, lancehenriksen, mcp, monochromemonday, monsterdon, muffinanevent, pdf, pinterest sees, plushie color, plushie colour, silentsunday, ssh, wintersonnenwende.

| term | label | kind | why |
|---|---|---|---|
| aesthetic plushie | noise | kind | A specific type of soft toy. |
| amigurumi | real | kind | A Japanese craft of crocheting small stuffed animals. |
| amodei | real | thing | Refers to Dario Amodei, CEO of Anthropic. |
| anthropic | too_late | thing | An artificial intelligence research company. |
| archive | noise | thing | Refers to Anna's Archive shadow library. |
| astra | real | thing | Refers to the GPT-6.3 Astra AI model. |
| aws | real | thing | Amazon Web Services cloud computing platform. |
| bhoot wala | noise | filler | Everyday phrasing or partial search query. |
| big squishy | real | kind | A general description for a toy. |
| black friday | too_late | thing | A recurring annual shopping holiday event. |
| british royalty | noise | kind | A broad category of monarchs and family. |
| character aesthetic | noise | kind | A creative visual style for fictional characters. |
| cinnamon | noise | kind | A spice used in food and desserts. |
| claude code | real | thing | A specific software development tool. |
| coding agent | real | kind | A type of AI tool that writes software. |
| coding agents | too_late | kind | Plural form of a software category. |
| collectible card | real | kind | A type of hobby item or trading card. |
| cranberry | noise | kind | A tart red fruit used in cooking. |
| crypto | real | kind | General term for cryptocurrency and blockchain tech. |
| cryptography | real | kind | The academic and technical field of secure communication. |
| dario | real | thing | Refers to AI executive Dario Amodei. |
| data center | too_late | kind | A physical facility housing computer systems. |
| deepseek | real | thing | An artificial intelligence company and model series. |
| devs | noise | filler | A common slang term for software developers. |
| discrete | noise | filler | A fragment of a math problem name. |
| door kick | too_late | thing | An action or meme trope. |
| drop plushie | noise | kind | A specific type of limited release toy. |
| drop random | noise | filler | A generic internet phrase. |
| encryption | real | kind | A technical method of securing data. |
| ergo | real | thing | An open-weights AI model by Amazon. |
| fest | noise | filler | Shortened everyday word for festival. |
| fotomontag | noise | thing | An image editing meme format. |
| frankievalli | noise | thing | Refers to the specific singer and cultural figure. |
| game awards | real | thing | An annual industry event. |
| gamedev | real | kind | The industry or hobby of making video games. |
| glow | noise | filler | A common everyday word used in beauty contexts. |
| gpu | real | kind | A hardware component used for computing. |
| gta | real | thing | Refers to the Grand Theft Auto video game franchise. |
| hackers | noise | filler | A general group of people, not a specific entity. |
| handsholdinghands | noise | thing | An internet meme format. |
| harry potter | real | thing | Names a specific franchise and brand. |
| holidaygrumpyasong | noise | thing | Names a specific meme format. |
| holidaysweetsamovie | noise | thing | Names a specific meme concept. |
| horrible december | noise | thing | Names a specific seasonal meme topic. |
| horror game | real | kind | Names a genre of games. |
| ice cream | noise | kind | Names a food and dessert type. |
| internet friends | noise | thing | Names a specific comic title. |
| kirby | real | thing | Names a specific game character and series. |
| labs | noise | filler | An everyday word used as a common noun. |
| lancehenriksen | noise | thing | Names a specific person. |
| laravel rust | real | thing | Names a specific software framework project. |
| lego | too_late | thing | Names a specific toy brand. |
| lil | noise | filler | An everyday prefix or abbreviation. |
| mcp | noise | thing | Names a specific technology standard. |
| merch | noise | filler | An everyday commercial term. |
| meta | noise | filler | Everyday internet and gaming slang. |
| mina | real | thing | Names a specific video game character or person. |
| monochromemonday | noise | thing | Names a recurring hashtag trend. |
| monsterdon | noise | thing | Names a specific online community or meme. |
| muffinanevent | noise | thing | Names a specific meme event. |
| muse | too_late | thing | Names a specific AI model series. |
| music ibran | noise | filler | An everyday phrase combined with a random name. |
| nike | too_late | thing | Names a specific apparel brand. |
| nsa | real | thing | Names a specific government agency. |
| offline | noise | filler | An everyday adjective. |
| openai | real | thing | Names a specific technology company. |
| opus | real | thing | Names a specific AI model version. |
| p-256 | real | thing | Names a specific cryptographic standard. |
| pastries | noise | kind | Names a category of baked goods. |
| pastry | noise | kind | Names a type of baked good. |
| pdf | noise | thing | Names a technical document format. |
| pies | noise | kind | Names a type of baked dish. |
| pinterest sees | noise | thing | Names a specific internet meme format. |
| plushie color | noise | thing | Names a specific internet trend topic. |
| plushie colour | noise | thing | Names a specific internet trend topic. |
| post-quantum cryptography | real | kind | Names a technical field of study. |
| prompt | real | kind | Names an AI technical concept. |
| pumpkin | too_late | kind | Names a type of squash and fruit. |
| pumpkin pie | noise | kind | Names a specific dish. |
| random meme | noise | filler | An everyday descriptive phrase. |
| rattle | real | thing | Names a specific programming language and parser by Anthropic. |
| remake | noise | filler | Everyday word used generally. |
| roblox gana | noise | filler | Unrelated spam tags under gameplay shorts. |
| rust | too_late | thing | Names a specific programming language. |
| satellites | real | kind | Refers to orbital data center hardware. |
| scificharactersrules | noise | filler | Hashtag added with no context. |
| sees character | noise | filler | Ordinary descriptive phrase. |
| serum | real | kind | Type of beauty product. |
| showcase | noise | filler | Everyday action verb. |
| silentsunday | noise | thing | A recurring hashtag event on social media. |
| simulator | noise | kind | A genre of video games. |
| skincare routine | noise | kind | A type of personal care regimen. |
| skydive | real | thing | Names a specific open-source software alternative. |
| spacex | real | thing | Names a specific aerospace company. |
| ssh | noise | thing | Names a specific secure network protocol. |
| stuffing | too_late | kind | A type of food dish. |
| thanksgiving dessert | too_late | kind | A category of holiday food. |
| thegameawards | real | thing | Names a specific annual event. |
| twitch | too_late | thing | Names a specific live streaming platform. |
| unbox | too_late | filler | Everyday action word. |
| verified | noise | filler | Ordinary technical and account status word. |
| vtuber | real | kind | A type of online entertainer. |
| wholesome snack | noise | kind | A category of food items. |
| wintersonnenwende | noise | thing | Names a specific seasonal event. |
| winterweatherashow | noise | filler | Filler text or random phrase. |
| wishlist | noise | kind | A common feature or list type in gaming. |
| xqc | too_late | thing | Names a specific internet streamer. |
| yarn | noise | kind | A type of crafting material and hobby supply. |
| zelda | too_late | thing | Names a specific video game franchise and character. |
| zelda movie | real | thing | Names a specific upcoming film adaptation. |
