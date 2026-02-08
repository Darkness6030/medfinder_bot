import asyncio

from rewire import Space, DependenciesModule, LoaderModule, LifecycleModule


async def main():
    async with Space().init().use():
        import rewire_sqlmodel

        await LoaderModule.get().discover().load()
        await DependenciesModule.get().add(
            rewire_sqlmodel.plugin
        ).solve()

        await LifecycleModule.get().start()


if __name__ == '__main__':
    asyncio.run(main())
