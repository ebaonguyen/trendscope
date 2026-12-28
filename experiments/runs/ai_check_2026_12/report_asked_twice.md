# AI check on the hand labels (gemini-3.5-flash-lite)

110 of 110 terms answered. Pass = at least 40% of noise rejected and at most 5% of real trends lost.

| reject | noise rejected | real or too_late lost | pass |
|---|---:|---:|---|
| filler | 22 of 57 | 1 of 70 | no |
| filler + kind | 35 of 57 | 19 of 70 | no |

**filler** loses: mina. Noise left: aesthetic plushie, archive, bhoot wala, british royalty, character aesthetic, cinnamon, cranberry, discrete, drop plushie, drop random, fest, fotomontag, frankievalli, hackers, handsholdinghands, ice cream, internet friends, lancehenriksen, mcp, merch, pastries, pastry, pdf, pies, pumpkin pie, remake, roblox gana, silentsunday, simulator, skincare routine, ssh, wholesome snack, wintersonnenwende, wishlist, yarn.

**filler + kind** loses: amigurumi, big squishy, coding agent, coding agents, collectible card, crypto, cryptography, data center, encryption, gamedev, gpu, horror game, mina, post-quantum cryptography, prompt, serum, stuffing, thanksgiving dessert, vtuber. Noise left: archive, british royalty, discrete, drop random, fest, fotomontag, frankievalli, hackers, handsholdinghands, internet friends, lancehenriksen, mcp, merch, pastry, pdf, pies, remake, roblox gana, silentsunday, ssh, wintersonnenwende, wishlist.

| term | label | kind | why |
|---|---|---|---|
| aesthetic plushie | noise | kind | A specific kind of toy or collectible. |
| amigurumi | real | kind | A Japanese craft hobby of crocheting stuffed animals. |
| amodei | real | thing | Refers to a specific person, Dario Amodei. |
| anthropic | too_late | thing | Names a specific technology company. |
| archive | noise | thing | Refers to a specific website or platform. |
| astra | real | thing | Names a specific AI model version. |
| aws | real | thing | Names a specific cloud computing platform. |
| bhoot wala | noise | kind | Refers to a specific game or video category. |
| big squishy | real | kind | A specific type of soft toy. |
| black friday | too_late | thing | Names a specific shopping event. |
| british royalty | noise | unsure | thing: Refers to a specific group of people. / kind: It names a specific group of people. |
| character aesthetic | noise | kind | A style or theme for fictional characters. |
| cinnamon | noise | kind | Refers to a spice used in food. |
| claude code | real | thing | Names a specific software development tool. |
| coding agent | real | kind | A general type of AI software tool. |
| coding agents | too_late | kind | A general category of AI software tools. |
| collectible card | real | kind | A type of physical or digital item. |
| cranberry | noise | kind | Refers to a fruit and flavor. |
| crypto | real | kind | A general technical and financial topic. |
| cryptography | real | kind | A technical field of study and practice. |
| dario | real | thing | Refers to a specific person by first name. |
| data center | too_late | kind | A type of physical infrastructure facility. |
| deepseek | real | thing | Names a specific AI company and platform. |
| devs | noise | filler | An everyday slang word for developers. |
| discrete | noise | unsure | filler: An everyday mathematical and descriptive word. / kind: It names a mathematical and technical topic. |
| door kick | too_late | thing | A specific meme or internet video trope. |
| drop plushie | noise | kind | A specific type of limited-edition plush toy. |
| drop random | noise | unsure | thing: An internet meme or slang phrase. / filler: It is a generic internet phrase. |
| encryption | real | kind | A technical security topic. |
| ergo | real | thing | Names a specific open-weights AI model. |
| fest | noise | unsure | filler: An everyday word part of a festival name. / thing: It refers to a specific event series like Steam Next Fest. |
| fotomontag | noise | thing | A specific image editing format and meme style. |
| frankievalli | noise | thing | Names a specific musical artist. |
| game awards | real | thing | Names a specific annual event. |
| gamedev | real | kind | A technical topic and industry hobby. |
| glow | noise | filler | An everyday beauty and skin term. |
| gpu | real | kind | A type of computer hardware component. |
| gta | real | thing | Names a specific video game franchise. |
| hackers | noise | unsure | filler: A general group of people. / kind: It is a general technical category word. |
| handsholdinghands | noise | thing | A specific meme format on social media. |
| harry potter | real | thing | It names a specific franchise and magical universe. |
| holidaygrumpyasong | noise | filler | It lacks context or usage as a named entity. |
| holidaysweetsamovie | noise | filler | It lacks context or usage as a named entity. |
| horrible december | noise | filler | It lacks context or usage as a named entity. |
| horror game | real | kind | It names a general genre of video games. |
| ice cream | noise | kind | It names a general category of sweet frozen food. |
| internet friends | noise | thing | It names a specific xkcd comic and concept. |
| kirby | real | thing | It refers to a specific video game character. |
| labs | noise | filler | It is an everyday noun referring to research facilities. |
| lancehenriksen | noise | unsure | filler: It lacks context or usage as a named entity. / thing: It names a specific person. |
| laravel rust | real | thing | It names a specific software framework combination and project. |
| lego | too_late | thing | It names a specific toy brand and building blocks. |
| lil | noise | filler | It is an everyday prefix or slang fragment. |
| mcp | noise | thing | It names a specific technical protocol and standard. |
| merch | noise | unsure | filler: It is an everyday commercial term for merchandise. / kind: It is a general category of products. |
| meta | noise | filler | It is a generic tag or prefix used across unrelated videos. |
| mina | real | filler | It lacks clear context or usage here. |
| monochromemonday | noise | filler | It lacks context or usage as a named entity. |
| monsterdon | noise | filler | It lacks context or usage as a named entity. |
| muffinanevent | noise | filler | It lacks context or usage as a named entity. |
| muse | too_late | thing | It names specific AI video and model versions. |
| music ibran | noise | filler | It lacks coherent context and acts as unrelated tags. |
| nike | too_late | thing | It names a specific athletic brand and company. |
| nsa | real | thing | It names a specific government intelligence agency. |
| offline | noise | filler | It is an everyday descriptive word about network status. |
| openai | real | thing | It names a specific artificial intelligence company. |
| opus | real | thing | It names a specific AI model version. |
| p-256 | real | thing | It names a specific cryptographic curve standard. |
| pastries | noise | kind | It names a general type of baked goods. |
| pastry | noise | unsure | filler: It lacks specific post context here. / kind: It names a broad type of baked food. |
| pdf | noise | unsure | thing: It names a common file format extension. / kind: It indicates a document format type. |
| pies | noise | unsure | filler: It lacks context or usage as a named entity. / kind: It is a general category of baked goods. |
| pinterest sees | noise | filler | It lacks context or usage as a named entity. |
| plushie color | noise | filler | It lacks context or usage as a named entity. |
| plushie colour | noise | filler | It lacks context or usage as a named entity. |
| post-quantum cryptography | real | kind | It names a specific technical field of cryptography. |
| prompt | real | kind | It names a technical input concept in AI. |
| pumpkin | too_late | thing | It names a specific type of squash. |
| pumpkin pie | noise | kind | It names a specific dessert dish. |
| random meme | noise | filler | It lacks context or usage as a named entity. |
| rattle | real | thing | It names a specific language and parser by Anthropic. |
| remake | noise | unsure | filler: It is an ordinary English word used generally. / kind: Names a common type of video game product. |
| roblox gana | noise | unsure | filler: It is an unrelated phrase in short video titles. / thing: Names a specific video game gameplay trend. |
| rust | too_late | thing | It names a specific programming language used in tech. |
| satellites | real | unsure | filler: It is an ordinary plural noun without specific branding. / kind: Names a technical hardware topic. |
| scificharactersrules | noise | filler | It is a hashtag or tag string. |
| sees character | noise | filler | It is a generic phrase rather than a proper name. |
| serum | real | kind | It refers to a category of skincare products. |
| showcase | noise | filler | It is an ordinary English action or noun. |
| silentsunday | noise | thing | It names a specific recurring social media event. |
| simulator | noise | kind | It refers to a category of video games. |
| skincare routine | noise | kind | It refers to a common personal care habit or interest. |
| skydive | real | thing | It names a specific open-source software project. |
| spacex | real | thing | It names a specific aerospace company. |
| ssh | noise | thing | It names a specific network protocol and technology. |
| stuffing | too_late | kind | It refers to a specific type of food dish. |
| thanksgiving dessert | too_late | kind | It refers to a type of holiday food dish. |
| thegameawards | real | thing | It names a specific annual gaming event. |
| twitch | too_late | thing | It names a specific streaming platform and brand. |
| unbox | too_late | unsure | filler: It is a common action verb used in video tags. / kind: Names a common type of video genre and activity. |
| verified | noise | filler | It is a general adjective used in various software contexts. |
| vtuber | real | kind | It refers to a type of online creator persona. |
| wholesome snack | noise | kind | It refers to a category of food items. |
| wintersonnenwende | noise | thing | It names a specific seasonal event or holiday. |
| winterweatherashow | noise | filler | It is an arbitrary string or meme tag. |
| wishlist | noise | unsure | filler: It is a common gaming feature action. / kind: Names a common e-commerce and gaming feature. |
| xqc | too_late | thing | It names a specific online streamer person. |
| yarn | noise | kind | It refers to a crafting hobby material. |
| zelda | too_late | thing | It names a specific game and movie franchise. |
| zelda movie | real | thing | It names a specific upcoming film project. |

