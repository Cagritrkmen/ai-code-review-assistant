def read_port(env):
    try:
        return int(env["PORT"])
    except:
        return 8080
