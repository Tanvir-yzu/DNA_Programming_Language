# DNA 🧬 Programming Language v0.5.0 — বাংলা নির্দেশিকা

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
