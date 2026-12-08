from network.connection import connect_to_peer

client = connect_to_peer("127.0.0.1", 9999)

client.sendall("Hello Alice".encode("utf-8"))

client.close()