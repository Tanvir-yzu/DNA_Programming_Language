# DNA 🧬 Programming Language v0.5.4 — বাংলা নির্দেশিকা

ফাইল হবে `.dna`। Python-এর মতো indentation এবং LLVM native compiler; code type-safe করার জন্য static typing, checked arithmetic, heap ownership ও lexical borrowing ব্যবহার করা হয়।

```powershell
python -m dna run examples/hello.dna
python -m dna run examples/ownership.dna
python -m dna build examples/ownership.dna -O 3 -o dna-demo.exe
.\dna-demo.exe
```

`heap(n)` দিয়ে runtime-size integer buffer তৈরি করো। `move` পুরোনো owner নিষ্ক্রিয় করে, `borrow` read-only access, `borrow_mut` exclusive mutable access দেয়। Scope শেষ হলে borrow শেষ হয়। Normal block/function exit-এ compiler automatic free করে; GC লাগে না। Borrow checker বর্তমানে restricted lexical subset; Rust সমমানের complete proof নয়।

Linux x64 পরীক্ষা হয়েছে, Windows ও macOS-এ আলাদা যাচাই লাগবে।

## Self-hosting bootstrap

`bootstrap/compiler.dna` DNA ভাষাতেই লেখা। Generated C seed দিয়ে native compiler build করলে Python ছাড়া একই compiler পুনরায় তৈরি করা যায়। Stage2, Stage3 ও Stage4 output একই। এটি সীমিত brace-syntax subset; পুরো LLVM compiler, static ownership checker ও Python-style syntax এখনো port হয়নি। বিস্তারিত bootstrap/README.md।

## Native CLI (Python ছাড়াই)
PowerShell-এ project root থেকে `.\native\build-native.cmd` চালিয়ে `$env:Path = "$PWD\bin;$env:Path"` দাও। তারপর `dna run main.dna` চালালে `total 30` দেখাবে। Rust-এর মতো লিখতে [এই উদাহরণটি](examples/rust_style.dna) দেখো।

`main.dna` ফাইলে শুধু `print("Tanvir")` লিখলেই চলবে। একাধিক `print` আলাদা লাইনে লেখো। পূর্ণ modern compiler-এর জন্য `python -m dna` ব্যবহার করো।

## লোকাল ওয়েব সার্ভার

`dna serve server.dna` চালিয়ে ব্রাউজারে [হোমপেজ](http://127.0.0.1:8000/) খোলো। [server.dna](server.dna) ফাইলের কোড দিয়ে যোগফল হিসাব করা হয়। [JSON API](http://127.0.0.1:8000/api/sum?input=100) থেকে সরাসরি ফলাফল দেখতে পারো।

```python
# GET / text/html
def main() -> int:
    print("<h1>Hello from DNA!</h1>")
    return 0
```

নিজের পেজ বানাতে ওপরের কোডটি `hello.dna` নামে সেভ করে `dna serve hello.dna --port 8080` চালাও। তারপর [এই ঠিকানায়](http://127.0.0.1:8080/) যাও। কোড বদলালে Ctrl+C দিয়ে থামিয়ে আবার চালাও। Python 3.10+ ও LLVM লাগবে। শুধু বিশ্বস্ত কোড ব্যবহার করো। সার্ভারটি শুধু এই কম্পিউটার থেকে খোলা যায়।

## DNA Doctor

`dna doctor main.dna` প্রথমে কোড পরীক্ষা করে। কোনো ত্রুটি না থাকলে প্রোগ্রাম চালিয়ে **PROGRAM OUTPUT** অংশে ফলাফল দেখায়। তাই শুধু বিশ্বস্ত কোডে এই কমান্ড ব্যবহার করো। ভুল থাকলে ফাইলের নাম, লাইন ও কলাম নম্বর দেখাবে। `^` চিহ্নটি ভুলের জায়গা দেখায়। চালানোর জন্য Python 3.10+ ও LLVM টুলচেইন লাগবে।

- `dna doctor main.dna --check-only` প্রোগ্রাম না চালিয়ে শুধু রিপোর্ট দেখাবে।
- `dna doctor main.dna --strict` চালালে সতর্কতা থাকলেও প্রোগ্রাম চলবে না।
- `dna doctor main.dna --json` প্রোগ্রাম না চালিয়ে JSON রিপোর্ট দেবে।

প্রথম ভুলটি ঠিক করে আবার পরীক্ষা করো। সব ধরনের রানটাইম বা লজিকের ভুল এভাবে ধরা যায় না।
