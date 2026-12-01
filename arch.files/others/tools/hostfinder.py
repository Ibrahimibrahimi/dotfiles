import socket

host = input("Enter host ip : ")

try :
    print(socket.gethostbyaddr(host)[0])
except Exception as e:
    print("Error : ", e)
    
